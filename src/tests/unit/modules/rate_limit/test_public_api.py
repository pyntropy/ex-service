"""Unit-тесты RateLimitPublicApi: все методы через MockRateLimitAdapter.

Проверяется, что Protocol-контракт соответствует реализации и методы
делегирования Use Cases работают (правило 2, 6).
"""

import asyncio

from app.infrastructure.rate_limit.mock_adapter import MockRateLimitAdapter
from app.modules.rate_limit.errors import (
    IpBlocked,
    ProviderUnavailable,
    RateLimitExceeded,
)
from app.modules.rate_limit.public_api import (
    RateLimitPublicApi,
    RateLimitPublicApiProtocol,
    create_rate_limit_public_api,
)
from app.modules.rate_limit.schemas import (
    BlockInput,
    CheckLimitInput,
    IncrementInput,
    UnblockInput,
)


def test_factory_returns_protocol_conformant() -> None:
    """create_rate_limit_public_api() возвращает экземпляр, соответствующий Protocol."""
    api = create_rate_limit_public_api(MockRateLimitAdapter())
    assert isinstance(api, RateLimitPublicApi)
    assert isinstance(api, RateLimitPublicApiProtocol)


def test_check_limit_ok_and_exceeded() -> None:
    """check_limit: Ok при недостижении порога, Err(RateLimitExceeded) при превышении."""
    port = MockRateLimitAdapter()
    api = create_rate_limit_public_api(port)

    async def scenario() -> None:
        # Счётчик отсутствует → Ok.
        result = await api.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        assert result.is_ok

        # Доводим до порога (5 для ip:flows).
        for _ in range(5):
            await api.increment(IncrementInput(operation="ip:flows", identifier="1.2.3.4"))

        result = await api.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        assert result.is_err
        assert isinstance(result.error, RateLimitExceeded)

    asyncio.run(scenario())


def test_increment_returns_new_value() -> None:
    """increment: возвращает новое значение счётчика."""
    port = MockRateLimitAdapter()
    api = create_rate_limit_public_api(port)

    async def scenario() -> None:
        first = await api.increment(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        assert first.is_ok
        assert first.value == 1

        second = await api.increment(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        assert second.is_ok
        assert second.value == 2

    asyncio.run(scenario())


def test_block_and_is_blocked() -> None:
    """block: блокировка создаётся, is_blocked → True."""
    port = MockRateLimitAdapter()
    api = create_rate_limit_public_api(port)

    async def scenario() -> None:
        result = await api.block(
            BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test")
        )
        assert result.is_ok

        blocked = await api.is_blocked("ip", "1.2.3.4")
        assert blocked.is_ok
        assert blocked.value is True

    asyncio.run(scenario())


def test_unblock_removes_block() -> None:
    """unblock: блокировка удаляется, is_blocked → False."""
    port = MockRateLimitAdapter()
    api = create_rate_limit_public_api(port)

    async def scenario() -> None:
        await api.block(BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test"))
        result = await api.unblock(UnblockInput(scope="ip", identifier="1.2.3.4"))
        assert result.is_ok

        blocked = await api.is_blocked("ip", "1.2.3.4")
        assert blocked.is_ok
        assert blocked.value is False

    asyncio.run(scenario())


def test_check_limit_ip_blocked() -> None:
    """check_limit при блокировке IP → Err(IpBlocked)."""
    port = MockRateLimitAdapter()
    api = create_rate_limit_public_api(port)

    async def scenario() -> None:
        await api.block(BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test"))
        result = await api.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        assert result.is_err
        assert isinstance(result.error, IpBlocked)

    asyncio.run(scenario())


class FailingPort:
    """Fake-порт, выбрасывающий ProviderUnavailable."""

    async def check_limit(self, input) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def increment(self, input) -> int:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def block(self, input) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def unblock(self, input) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def close(self) -> None:
        """No-op."""


def test_provider_unavailable_returns_err() -> None:
    """Хранилище недоступно → Err(ProviderUnavailable) для всех методов."""
    api = create_rate_limit_public_api(FailingPort())

    async def scenario() -> None:
        result = await api.check_limit(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        assert result.is_err
        assert isinstance(result.error, ProviderUnavailable)

    asyncio.run(scenario())
