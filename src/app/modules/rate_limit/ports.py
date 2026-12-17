"""Порты модуля rate_limit: контракты хранилища rate-limit (приватно).

Модуль не знает об адаптерах (правила 1 и 7 архитектуры): зависимости
инжектятся в Use Case через конструктор; реализации —
infrastructure/rate_limit/ (ValkeyRateLimitAdapter, MockRateLimitAdapter).

RateLimitPort — контракт хранилища: Use Case решает про пороги, окна и
блокировки и дерёт порт (check_limit/increment/block/is_blocked/unblock).
"""

from typing import Protocol

from app.modules.rate_limit.schemas import (
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)


class RateLimitPort(Protocol):
    """Контракт хранилища rate-limit (Valkey).

    Адаптеры не содержат бизнес-логики: только счётчики (INCR + TTL) и
    блокировки (SET + TTL). Решения (какой порог, какое окно, когда блокировать)
    принимает Use Case.
    """

    async def check_limit(self, input: CheckLimitInput) -> None:
        """Проверяет лимит (GET + сравнение с порогом).

        Args:
            input: операция, идентификатор.

        Raises:
            RateLimitExceeded: порог превышен.
            IpBlocked: IP заблокирован.
            AccountLocked: учётка заблокирована.
            ProviderUnavailable: Valkey недоступен.
        """
        ...

    async def increment(self, input: IncrementInput) -> int:
        """Инкрементирует счётчик (INCR + TTL).

        Args:
            input: операция, идентификатор.

        Returns:
            новое значение счётчика.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        ...

    async def block(self, input: BlockInput) -> None:
        """Блокирует IP или учётку (SET + TTL).

        Args:
            input: scope, идентификатор, длительность, причина.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        ...

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Проверяет, заблокирован ли IP или учётка.

        Args:
            scope: ip или acct.
            identifier: IP или HMAC логина.

        Returns:
            True если заблокирован, False иначе.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        ...

    async def unblock(self, input: UnblockInput) -> None:
        """Разблокирует IP или учётку (DEL).

        Args:
            input: scope, идентификатор.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        ...
