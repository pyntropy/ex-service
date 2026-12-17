"""Unit-тесты BlockUseCase/UnblockUseCase: MockRateLimitAdapter, без БД и HTTP.

Проверяются: создание блокировки (is_blocked → True), разблокировка
(is_blocked → False), ProviderUnavailable при недоступном Valkey.
"""

import asyncio

from app.infrastructure.rate_limit.mock_adapter import MockRateLimitAdapter
from app.modules.rate_limit.errors import ProviderUnavailable
from app.modules.rate_limit.schemas import BlockInput, UnblockInput
from app.modules.rate_limit.use_cases.block import BlockUseCase
from app.modules.rate_limit.use_cases.unblock import UnblockUseCase


def test_block_sets_block_and_is_blocked_true() -> None:
    """block: блокировка создаётся, is_blocked → True."""
    port = MockRateLimitAdapter()
    block_uc = BlockUseCase(port)
    unblock_uc = UnblockUseCase(port)

    async def scenario() -> None:
        await block_uc.execute(
            BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test")
        )
        assert await port.is_blocked("ip", "1.2.3.4") is True
        await unblock_uc.execute(UnblockInput(scope="ip", identifier="1.2.3.4"))

    asyncio.run(scenario())


def test_unblock_removes_block_and_is_blocked_false() -> None:
    """unblock: блокировка удаляется, is_blocked → False."""
    port = MockRateLimitAdapter()
    block_uc = BlockUseCase(port)
    unblock_uc = UnblockUseCase(port)

    async def scenario() -> None:
        await block_uc.execute(
            BlockInput(scope="acct", identifier="hmac-login", duration=1800, reason="test")
        )
        assert await port.is_blocked("acct", "hmac-login") is True
        await unblock_uc.execute(UnblockInput(scope="acct", identifier="hmac-login"))
        assert await port.is_blocked("acct", "hmac-login") is False

    asyncio.run(scenario())


class FailingPort:
    """Fake-порт, выбрасывающий ProviderUnavailable при block/unblock."""

    async def check_limit(self, input) -> None:
        """Не используется в этом тесте."""

    async def increment(self, input) -> int:
        """Не используется в этом тесте."""
        return 0

    async def block(self, input) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Не используется в этом тесте."""
        return False

    async def unblock(self, input) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def close(self) -> None:
        """No-op."""


def test_block_propagates_provider_unavailable() -> None:
    """Хранилище недоступно при block → ProviderUnavailable."""
    use_case = BlockUseCase(FailingPort())

    async def scenario() -> None:
        try:
            await use_case.execute(
                BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test")
            )
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError("ожидался ProviderUnavailable")

    asyncio.run(scenario())


def test_unblock_propagates_provider_unavailable() -> None:
    """Хранилище недоступно при unblock → ProviderUnavailable."""
    use_case = UnblockUseCase(FailingPort())

    async def scenario() -> None:
        try:
            await use_case.execute(UnblockInput(scope="ip", identifier="1.2.3.4"))
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError("ожидался ProviderUnavailable")

    asyncio.run(scenario())
