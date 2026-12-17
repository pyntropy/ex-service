"""Unit-тесты ValkeyRateLimitAdapter: FakeValkey-клиент (in-memory), без сети.

Поведение проверяется против контракта RateLimitPort: check_limit/increment/
block/is_blocked/unblock; TTL (окна сброса); fail-closed (ProviderUnavailable).
"""

import asyncio

from app.infrastructure.rate_limit.valkey_adapter import ValkeyRateLimitAdapter
from app.modules.rate_limit.errors import (
    ProviderUnavailable,
    RateLimitExceeded,
)
from app.modules.rate_limit.schemas import (
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)


class FakeValkeyClient:
    """In-memory fake async-клиента Valkey: get/incr/expire/set/delete."""

    def __init__(self) -> None:
        """Инициализирует пустое хранилище и журнал expire-вызовов."""
        self.store: dict[str, str] = {}
        self.expire_calls: list[tuple[str, int]] = []
        self.closed = False

    async def get(self, key: str) -> str | None:
        """Читает значение; None если ключа нет."""
        return self.store.get(key)

    async def incr(self, key: str) -> int:
        """INCR: увеличивает счётчик, возвращает новое значение."""
        value = int(self.store.get(key, "0")) + 1
        self.store[key] = str(value)
        return value

    async def expire(self, key: str, seconds: int) -> bool:
        """Записывает TTL-вызов в журнал."""
        self.expire_calls.append((key, seconds))
        return True

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        """SET с TTL."""
        self.store[key] = value
        if ex is not None:
            self.expire_calls.append((key, ex))
        return True

    async def delete(self, key: str) -> int:
        """Удаляет ключ; возвращает 1 если ключ существовал."""
        return 1 if self.store.pop(key, None) is not None else 0

    async def aclose(self) -> None:
        """Отмечает закрытие клиента."""
        self.closed = True


def test_check_limit_ok_when_missing() -> None:
    """check_limit: счётчик отсутствует → лимит не превышен."""
    client = FakeValkeyClient()
    adapter = ValkeyRateLimitAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        await adapter.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))

    asyncio.run(scenario())


def test_check_limit_exceeded() -> None:
    """check_limit: счётчик = порог → RateLimitExceeded."""
    client = FakeValkeyClient()
    adapter = ValkeyRateLimitAdapter(client)  # type: ignore[arg-type]
    client.store["rl:ip:flows:1.2.3.4"] = "5"

    async def scenario() -> None:
        try:
            await adapter.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        except RateLimitExceeded:
            pass
        else:
            raise AssertionError("ожидался RateLimitExceeded")

    asyncio.run(scenario())


def test_increment_creates_counter_and_ttl() -> None:
    """increment: счётчик создаётся со значением 1, TTL = окно сброса."""
    client = FakeValkeyClient()
    adapter = ValkeyRateLimitAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        new_value = await adapter.increment(
            IncrementInput(operation="ip:otp", identifier="1.2.3.4")
        )
        assert new_value == 1
        assert client.store["rl:ip:otp:1.2.3.4"] == "1"
        assert client.expire_calls == [("rl:ip:otp:1.2.3.4", 3600)]

    asyncio.run(scenario())


def test_block_and_is_blocked() -> None:
    """block: SET + TTL; is_blocked → True."""
    client = FakeValkeyClient()
    adapter = ValkeyRateLimitAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        await adapter.block(
            BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test")
        )
        assert client.store["block:ip:1.2.3.4"] == "test"
        assert await adapter.is_blocked("ip", "1.2.3.4") is True

    asyncio.run(scenario())


def test_unblock_removes_key() -> None:
    """unblock: DEL ключа; is_blocked → False."""
    client = FakeValkeyClient()
    adapter = ValkeyRateLimitAdapter(client)  # type: ignore[arg-type]
    client.store["block:ip:1.2.3.4"] = "test"

    async def scenario() -> None:
        await adapter.unblock(UnblockInput(scope="ip", identifier="1.2.3.4"))
        assert "block:ip:1.2.3.4" not in client.store
        assert await adapter.is_blocked("ip", "1.2.3.4") is False

    asyncio.run(scenario())


def test_close_closes_client() -> None:
    """close: закрывает клиент Valkey."""
    client = FakeValkeyClient()
    adapter = ValkeyRateLimitAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        await adapter.close()
        assert client.closed

    asyncio.run(scenario())


def test_valkey_error_raises_provider_unavailable() -> None:
    """ValkeyError из хранилища → ProviderUnavailable (fail-closed)."""

    class BrokenClient:
        """Клиент, выбрасывающий ValkeyError на любую команду."""

        async def get(self, key: str) -> str | None:
            from valkey.exceptions import ValkeyError

            raise ValkeyError("connection lost")

        async def incr(self, key: str) -> int:
            from valkey.exceptions import ValkeyError

            raise ValkeyError("connection lost")

        async def expire(self, key: str, seconds: int) -> bool:
            return True

        async def set(self, key: str, value: str, ex: int | None = None) -> bool:
            from valkey.exceptions import ValkeyError

            raise ValkeyError("connection lost")

        async def delete(self, key: str) -> int:
            from valkey.exceptions import ValkeyError

            raise ValkeyError("connection lost")

    adapter = ValkeyRateLimitAdapter(BrokenClient())  # type: ignore[arg-type]

    async def scenario() -> None:
        # check_limit → ProviderUnavailable.
        try:
            await adapter.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError("ожидался ProviderUnavailable")

    asyncio.run(scenario())
