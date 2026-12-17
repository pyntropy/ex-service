"""Публичный API модуля rate_limit: единственная точка входа для других модулей (правило 2).

Контракт RateLimitPublicApiProtocol регистрируется в ModuleRegistry через
create_rate_limit_public_api() в composition root (main.py): модуль не может
импортировать infrastructure с адаптерами, поэтому регистрация с инжектом
порта выполняется вне модуля (D-4).

Методы — обёртки над Use Cases: async, возвращают Result[T, DomainError],
не бросают исключений для ожидаемых ошибок (правило 5).
"""

from typing import Protocol, runtime_checkable

from app.core.result import Err, Ok, Result
from app.modules.rate_limit.errors import RateLimitError
from app.modules.rate_limit.ports import RateLimitPort
from app.modules.rate_limit.schemas import (
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)
from app.modules.rate_limit.use_cases.block import BlockUseCase
from app.modules.rate_limit.use_cases.check_rate_limit import CheckRateLimitUseCase
from app.modules.rate_limit.use_cases.increment_rate_limit import IncrementRateLimitUseCase
from app.modules.rate_limit.use_cases.unblock import UnblockUseCase


@runtime_checkable
class RateLimitPublicApiProtocol(Protocol):
    """Контракт публичного API модуля rate_limit."""

    async def check_limit(self, input: CheckLimitInput) -> Result[None, RateLimitError]:
        """Проверяет лимит перед дорогой операцией.

        Args:
            input: операция, идентификатор.

        Returns:
            Ok(None) при успехе; Err(RateLimitExceeded) при превышении порога;
            Err(IpBlocked)/Err(AccountLocked) при блокировке;
            Err(ProviderUnavailable) при недоступном Valkey.
        """
        ...

    async def increment(self, input: IncrementInput) -> Result[int, RateLimitError]:
        """Инкрементирует счётчик.

        Args:
            input: операция, идентификатор.

        Returns:
            Ok(новое значение счётчика); Err(ProviderUnavailable) при
            недоступном Valkey.
        """
        ...

    async def block(self, input: BlockInput) -> Result[None, RateLimitError]:
        """Блокирует IP или учётку.

        Args:
            input: scope, идентификатор, длительность, причина.

        Returns:
            Ok(None); Err(ProviderUnavailable) при недоступном Valkey.
        """
        ...

    async def is_blocked(self, scope: str, identifier: str) -> Result[bool, RateLimitError]:
        """Проверяет, заблокирован ли IP или учётка.

        Args:
            scope: ip или acct.
            identifier: IP или HMAC логина.

        Returns:
            Ok(True/False); Err(ProviderUnavailable) при недоступном Valkey.
        """
        ...

    async def unblock(self, input: UnblockInput) -> Result[None, RateLimitError]:
        """Разблокирует IP или учётку.

        Args:
            input: scope, идентификатор.

        Returns:
            Ok(None); Err(ProviderUnavailable) при недоступном Valkey.
        """
        ...


class RateLimitPublicApi:
    """Реализация RateLimitPublicApiProtocol: делегирует Use Cases."""

    def __init__(
        self,
        check_use_case: CheckRateLimitUseCase,
        increment_use_case: IncrementRateLimitUseCase,
        block_use_case: BlockUseCase,
        unblock_use_case: UnblockUseCase,
        port: RateLimitPort,
    ) -> None:
        """Сохраняет Use Cases и порт (инжект через конструктор, D-4).

        Args:
            check_use_case: сценарий проверки лимита.
            increment_use_case: сценарий инкремента счётчика.
            block_use_case: сценарий блокировки.
            unblock_use_case: сценарий разблокировки.
            port: хранилище rate-limit (для is_blocked).
        """
        self._check_use_case = check_use_case
        self._increment_use_case = increment_use_case
        self._block_use_case = block_use_case
        self._unblock_use_case = unblock_use_case
        self._port = port

    async def check_limit(self, input: CheckLimitInput) -> Result[None, RateLimitError]:
        """Проверяет лимит (делегирование Use Case).

        Args:
            input: операция, идентификатор.

        Returns:
            Ok(None) либо Err с доменной ошибкой.
        """
        try:
            await self._check_use_case.execute(input)
            return Ok(None)
        except RateLimitError as exc:
            return Err(exc)

    async def increment(self, input: IncrementInput) -> Result[int, RateLimitError]:
        """Инкрементирует счётчик (делегирование Use Case).

        Args:
            input: операция, идентификатор.

        Returns:
            Ok(новое значение) либо Err(ProviderUnavailable).
        """
        try:
            value = await self._increment_use_case.execute(input)
            return Ok(value)
        except RateLimitError as exc:
            return Err(exc)

    async def block(self, input: BlockInput) -> Result[None, RateLimitError]:
        """Блокирует IP или учётку (делегирование Use Case).

        Args:
            input: scope, идентификатор, длительность, причина.

        Returns:
            Ok(None) либо Err(ProviderUnavailable).
        """
        try:
            await self._block_use_case.execute(input)
            return Ok(None)
        except RateLimitError as exc:
            return Err(exc)

    async def is_blocked(self, scope: str, identifier: str) -> Result[bool, RateLimitError]:
        """Проверяет блокировку (делегирование порту).

        Args:
            scope: ip или acct.
            identifier: IP или HMAC логина.

        Returns:
            Ok(True/False) либо Err(ProviderUnavailable).
        """
        try:
            blocked = await self._port.is_blocked(scope, identifier)
            return Ok(blocked)
        except RateLimitError as exc:
            return Err(exc)

    async def unblock(self, input: UnblockInput) -> Result[None, RateLimitError]:
        """Разблокирует IP или учётку (делегирование Use Case).

        Args:
            input: scope, идентификатор.

        Returns:
            Ok(None) либо Err(ProviderUnavailable).
        """
        try:
            await self._unblock_use_case.execute(input)
            return Ok(None)
        except RateLimitError as exc:
            return Err(exc)


def create_rate_limit_public_api(port: RateLimitPort) -> RateLimitPublicApi:
    """Фабрика для composition root: собирает Use Cases с инжектом порта.

    Args:
        port: адаптер хранилища (ValkeyRateLimitAdapter или MockRateLimitAdapter).

    Returns:
        RateLimitPublicApi: готовый к регистрации в ModuleRegistry экземпляр.
    """
    return RateLimitPublicApi(
        CheckRateLimitUseCase(port),
        IncrementRateLimitUseCase(port),
        BlockUseCase(port),
        UnblockUseCase(port),
        port,
    )
