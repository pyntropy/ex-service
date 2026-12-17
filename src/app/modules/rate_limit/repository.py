"""Репозиторий модуля rate_limit: работа с записями в Valkey (приватно).

Тонкая обёртка над клиентом: get/incr/expire/set/delete для ключей
`rl:{operation}:{identifier}` (counter) и `block:{scope}:{identifier}` (string).
Бизнес-логика (пороги, окна, блокировки) — в Use Cases; repository только
выполняет запросы (правило 3).
"""

from typing import Any, cast

import valkey.asyncio as valkey


async def _await_valkey(result: Any) -> Any:
    """Await-обёртка для команд valkey.asyncio.

    valkey типизирует команды как Union[Awaitable[X], X] — pyright не может
    определить, является ли результат корутиной. Приводим к Any и await'им
    явно (runtime всегда возвращает coroutine в async-клиенте).
    """
    return await cast(Any, result)


class RateLimitRepository:
    """Доступ к записям rate-limit в Valkey (counter + string)."""

    def __init__(self, client: valkey.Valkey) -> None:
        """Сохраняет Valkey-клиент.

        Args:
            client: готовый async-клиент Valkey (decode_responses=True).
        """
        self._client = client

    @staticmethod
    def rl_key(operation: str, identifier: str) -> str:
        """Ключ Valkey для счётчика rate-limit."""
        return f"rl:{operation}:{identifier}"

    @staticmethod
    def block_key(scope: str, identifier: str) -> str:
        """Ключ Valkey для блокировки."""
        return f"block:{scope}:{identifier}"

    async def get(self, key: str) -> str | None:
        """Читает значение ключа.

        Args:
            key: ключ Valkey.

        Returns:
            значение или None, если ключ отсутствует.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        return await _await_valkey(self._client.get(key))

    async def incr(self, key: str) -> int:
        """Инкрементирует счётчик (INCR).

        Args:
            key: ключ Valkey.

        Returns:
            новое значение счётчика.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        return cast(int, await _await_valkey(self._client.incr(key)))

    async def expire(self, key: str, seconds: int) -> None:
        """Устанавливает TTL ключа.

        Args:
            key: ключ Valkey.
            seconds: TTL в секундах.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        await _await_valkey(self._client.expire(key, seconds))

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Записывает значение с TTL (SET + EXPIRE).

        Args:
            key: ключ Valkey.
            value: значение.
            ttl_seconds: TTL в секундах.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        await _await_valkey(self._client.set(key, value, ex=ttl_seconds))

    async def delete(self, key: str) -> None:
        """Удаляет ключ.

        Args:
            key: ключ Valkey.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        await _await_valkey(self._client.delete(key))

    async def close(self) -> None:
        """Закрывает Valkey-клиент (вызывается composition root при остановке)."""
        await self._client.aclose()
