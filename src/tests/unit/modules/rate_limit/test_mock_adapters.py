"""Unit-тесты MockRateLimitAdapter: поведение в памяти.

Проверяется, что mock-адаптер соответствует контракту RateLimitPort
и имитирует TTL (правило 7: mock обязателен).
"""

import asyncio

from app.infrastructure.rate_limit.mock_adapter import MockRateLimitAdapter
from app.modules.rate_limit.errors import RateLimitExceeded
from app.modules.rate_limit.schemas import (
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)


def test_mock_increment_and_check() -> None:
    """increment: счётчик растёт; check_limit: Ok до порога, Err после."""
    adapter = MockRateLimitAdapter()

    async def scenario() -> None:
        # ip:flows порог = 5.
        for _ in range(4):
            await adapter.increment(IncrementInput(operation="ip:flows", identifier="1.2.3.4"))
        # 4 < 5 → лимит не превышен.
        await adapter.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))

        await adapter.increment(IncrementInput(operation="ip:flows", identifier="1.2.3.4"))
        # 5 >= 5 → превышение.
        try:
            await adapter.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        except RateLimitExceeded:
            pass
        else:
            raise AssertionError("ожидался RateLimitExceeded")

    asyncio.run(scenario())


def test_mock_block_is_blocked_unblock() -> None:
    """block/is_blocked/unblock: блокировка создаётся, проверяется, снимается."""
    adapter = MockRateLimitAdapter()

    async def scenario() -> None:
        await adapter.block(
            BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test")
        )
        assert await adapter.is_blocked("ip", "1.2.3.4") is True

        await adapter.unblock(UnblockInput(scope="ip", identifier="1.2.3.4"))
        assert await adapter.is_blocked("ip", "1.2.3.4") is False

    asyncio.run(scenario())


def test_mock_expire_now_resets_counter() -> None:
    """expire_now: принудительное истечение TTL → счётчик сбрасывается."""
    adapter = MockRateLimitAdapter()

    async def scenario() -> None:
        await adapter.increment(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        key = "rl:ip:otp:1.2.3.4"
        adapter.expire_now(key)
        # Счётчик сброшен: лимит не превышен.
        await adapter.check_limit(CheckLimitInput(operation="ip:otp", identifier="1.2.3.4"))

    asyncio.run(scenario())


def test_mock_expire_now_removes_block() -> None:
    """expire_now: принудительное истечение TTL блокировки → is_blocked False."""
    adapter = MockRateLimitAdapter()

    async def scenario() -> None:
        await adapter.block(
            BlockInput(scope="acct", identifier="hmac-login", duration=3600, reason="test")
        )
        assert await adapter.is_blocked("acct", "hmac-login") is True
        adapter.expire_now("block:acct:hmac-login")
        assert await adapter.is_blocked("acct", "hmac-login") is False

    asyncio.run(scenario())


def test_mock_close_noop() -> None:
    """close: no-op (в памяти закрывать нечего)."""
    adapter = MockRateLimitAdapter()

    async def scenario() -> None:
        await adapter.close()  # не должно падать

    asyncio.run(scenario())
