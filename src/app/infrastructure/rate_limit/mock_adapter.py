"""Mock-адаптер Valkey для rate-limit: in-memory для тестов.

Реализует RateLimitPort без сети: хранит счётчики и блокировки в dict,
имитирует TTL (ручное истечение через expire_now). Поведение совпадает с
боевым адаптером: те же состояния, те же ошибки (правило 7: mock обязателен).
"""

from datetime import datetime

from app.modules.rate_limit.errors import RateLimitExceeded
from app.modules.rate_limit.schemas import (
    THRESHOLDS,
    WINDOWS,
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)


class MockRateLimitAdapter:
    """Реализация RateLimitPort в памяти: dict вместо Valkey, ручной TTL."""

    def __init__(self) -> None:
        """Инициализирует хранилище."""
        self._counters: dict[str, int] = {}
        self._blocks: dict[str, str] = {}
        self._expiry: dict[str, float] = {}

    @staticmethod
    def _rl_key(operation: str, identifier: str) -> str:
        """Ключ хранилища для счётчика."""
        return f"rl:{operation}:{identifier}"

    @staticmethod
    def _block_key(scope: str, identifier: str) -> str:
        """Ключ хранилища для блокировки."""
        return f"block:{scope}:{identifier}"

    def _now(self) -> float:
        """Текущее время (для имитации TTL)."""
        return datetime.now().timestamp()

    def expire_now(self, key: str) -> None:
        """Принудительно истечкает TTL ключа (для тестов).

        Args:
            key: ключ хранилища.
        """
        self._expiry[key] = self._now() - 1

    async def check_limit(self, input: CheckLimitInput) -> None:
        """Проверяет лимит: сравнение с порогом.

        Args:
            input: операция, идентификатор.

        Raises:
            RateLimitExceeded: порог превышен.
        """
        key = self._rl_key(input.operation, input.identifier)
        expiry = self._expiry.get(key)
        if expiry is not None and self._now() >= expiry:
            # TTL истёк — счётчик сбрасывается.
            self._counters.pop(key, None)
            self._expiry.pop(key, None)

        count = self._counters.get(key, 0)
        threshold = THRESHOLDS[input.operation]
        if count >= threshold:
            raise RateLimitExceeded()

    async def increment(self, input: IncrementInput) -> int:
        """Инкрементирует счётчик.

        Args:
            input: операция, идентификатор.

        Returns:
            новое значение счётчика.
        """
        key = self._rl_key(input.operation, input.identifier)
        self._counters[key] = self._counters.get(key, 0) + 1
        window = WINDOWS[input.operation]
        self._expiry[key] = self._now() + window
        return self._counters[key]

    async def block(self, input: BlockInput) -> None:
        """Блокирует IP или учётку.

        Args:
            input: scope, идентификатор, длительность, причина.
        """
        key = self._block_key(input.scope, input.identifier)
        self._blocks[key] = input.reason
        self._expiry[key] = self._now() + input.duration

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Проверяет, заблокирован ли IP или учётка.

        Args:
            scope: ip или acct.
            identifier: IP или HMAC логина.

        Returns:
            True если заблокирован, False иначе.
        """
        key = self._block_key(scope, identifier)
        expiry = self._expiry.get(key)
        if expiry is not None and self._now() >= expiry:
            # TTL истёк — блокировка снимается.
            self._blocks.pop(key, None)
            self._expiry.pop(key, None)
            return False
        return key in self._blocks

    async def unblock(self, input: UnblockInput) -> None:
        """Разблокирует IP или учётку.

        Args:
            input: scope, идентификатор.
        """
        key = self._block_key(input.scope, input.identifier)
        self._blocks.pop(key, None)
        self._expiry.pop(key, None)

    async def close(self) -> None:
        """No-op: в памяти закрывать нечего."""
