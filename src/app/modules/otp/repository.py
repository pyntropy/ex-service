"""Репозиторий модуля otp: работа с записями в Valkey (приватно).

Тонкая обёртка над клиентом: hset/expire/hgetall/hincrby/delete для ключей
`otp:{pre_auth_id}:{channel}`. Бизнес-логика (генерация кода, attempts,
TTL) — в Use Cases и адаптерах; repository только выполняет запросы (правило 3).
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


class OtpRepository:
    """Доступ к записям OTP в Valkey (hash на ключ `otp:{pre_auth_id}:{channel}`)."""

    def __init__(self, client: valkey.Valkey) -> None:
        """Сохраняет Valkey-клиент.

        Args:
            client: готовый async-клиент Valkey (decode_responses=True).
        """
        self._client = client

    @staticmethod
    def _key(pre_auth_id: str, channel: str) -> str:
        """Ключ Valkey для OTP-записи."""
        return f"otp:{pre_auth_id}:{channel}"

    async def hset(self, key: str, mapping: dict[str, str]) -> None:
        """Записывает hash по ключу.

        Args:
            key: ключ Valkey.
            mapping: поля hash.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        await _await_valkey(self._client.hset(key, mapping=mapping))

    async def expire(self, key: str, seconds: int) -> None:
        """Устанавливает TTL ключа (жёсткий, не sliding).

        Args:
            key: ключ Valkey.
            seconds: TTL в секундах.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        await _await_valkey(self._client.expire(key, seconds))

    async def hgetall(self, key: str) -> dict[str, str]:
        """Читает весь hash по ключу.

        Args:
            key: ключ Valkey.

        Returns:
            dict полей hash (пустой, если ключ отсутствует).

        Raises:
            ValkeyError: Valkey недоступен.
        """
        data = await _await_valkey(self._client.hgetall(key))
        return cast(dict[str, str], data)

    async def hincrby(self, key: str, field: str, amount: int) -> int:
        """Инкрементирует числовое поле hash.

        Args:
            key: ключ Valkey.
            field: имя поля.
            amount: величина инкремента.

        Returns:
            новое значение поля.

        Raises:
            ValkeyError: Valkey недоступен.
        """
        return cast(int, await _await_valkey(self._client.hincrby(key, field, amount)))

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
