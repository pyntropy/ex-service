"""Боевой адаптер Valkey для rate-limit (D-2).

Реализует RateLimitPort: счётчики `rl:{operation}:{identifier}` (INCR + TTL),
блокировки `block:{scope}:{identifier}` (SET + TTL). Генерация ключей,
пороги, окна — в Use Cases (модуль). Выбирается в composition root (main.py).

Valkey-клиент — async (valkey.asyncio.Valkey), так как весь сервис async.
"""

import structlog
import valkey.asyncio as valkey
from app.modules.rate_limit.errors import (
    ProviderUnavailable,
    RateLimitExceeded,
)
from app.modules.rate_limit.repository import RateLimitRepository
from app.modules.rate_limit.schemas import (
    THRESHOLDS,
    WINDOWS,
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)
from valkey.exceptions import ValkeyError

logger = structlog.get_logger()


class ValkeyRateLimitAdapter:
    """Реализация RateLimitPort через Valkey: счётчики + блокировки."""

    def __init__(
        self, client: valkey.Valkey, repository: RateLimitRepository | None = None
    ) -> None:
        """Сохраняет клиент и репозиторий.

        Args:
            client: async-клиент Valkey (decode_responses=True).
            repository: репозиторий (по умолчанию создаётся из клиента).
        """
        self._client = client
        self._repository = repository or RateLimitRepository(client)

    async def check_limit(self, input: CheckLimitInput) -> None:
        """Проверяет лимит: GET + сравнение с порогом.

        Args:
            input: операция, идентификатор.

        Raises:
            RateLimitExceeded: порог превышен.
            ProviderUnavailable: Valkey недоступен.
        """
        key = self._repository.rl_key(input.operation, input.identifier)
        try:
            value = await self._repository.get(key)
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="rate_limit_check")
            raise ProviderUnavailable() from None

        if value is not None:
            count = int(value)
            threshold = THRESHOLDS[input.operation]
            if count >= threshold:
                raise RateLimitExceeded()

    async def increment(self, input: IncrementInput) -> int:
        """Инкрементирует счётчик: INCR + TTL (окно сброса).

        Args:
            input: операция, идентификатор.

        Returns:
            новое значение счётчика.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        key = self._repository.rl_key(input.operation, input.identifier)
        try:
            new_value = await self._repository.incr(key)
            window = WINDOWS[input.operation]
            await self._repository.expire(key, window)
            return new_value
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="rate_limit_increment")
            raise ProviderUnavailable() from None

    async def block(self, input: BlockInput) -> None:
        """Блокирует IP или учётку: SET + TTL.

        Args:
            input: scope, идентификатор, длительность, причина.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        key = self._repository.block_key(input.scope, input.identifier)
        try:
            await self._repository.set(key, input.reason, input.duration)
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="rate_limit_block")
            raise ProviderUnavailable() from None

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Проверяет, заблокирован ли IP или учётка: GET.

        Args:
            scope: ip или acct.
            identifier: IP или HMAC логина.

        Returns:
            True если заблокирован, False иначе.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        key = self._repository.block_key(scope, identifier)
        try:
            value = await self._repository.get(key)
            return value is not None
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="rate_limit_is_blocked")
            raise ProviderUnavailable() from None

    async def unblock(self, input: UnblockInput) -> None:
        """Разблокирует IP или учётку: DEL.

        Args:
            input: scope, идентификатор.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        key = self._repository.block_key(input.scope, input.identifier)
        try:
            await self._repository.delete(key)
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="rate_limit_unblock")
            raise ProviderUnavailable() from None

    async def close(self) -> None:
        """Закрывает Valkey-клиент (вызывается composition root при остановке)."""
        await self._client.aclose()
