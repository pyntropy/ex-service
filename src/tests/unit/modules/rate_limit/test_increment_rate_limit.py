"""Unit-тесты IncrementRateLimitUseCase: MockRateLimitAdapter, без БД и HTTP.

Проверяются: создание/увеличение счётчика, TTL (окно сброса),
ProviderUnavailable при недоступном Valkey.
"""

import asyncio

from app.infrastructure.rate_limit.mock_adapter import MockRateLimitAdapter
from app.modules.rate_limit.errors import ProviderUnavailable
from app.modules.rate_limit.schemas import IncrementInput
from app.modules.rate_limit.use_cases.increment_rate_limit import IncrementRateLimitUseCase


def test_increment_creates_counter() -> None:
    """Increment: счётчик создаётся со значением 1."""
    port = MockRateLimitAdapter()
    use_case = IncrementRateLimitUseCase(port)

    async def scenario() -> None:
        value = await use_case.execute(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        assert value == 1

    asyncio.run(scenario())


def test_increment_increments_counter() -> None:
    """Increment: счётчик увеличивается при повторных вызовах."""
    port = MockRateLimitAdapter()
    use_case = IncrementRateLimitUseCase(port)

    async def scenario() -> None:
        first = await use_case.execute(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        second = await use_case.execute(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        assert first == 1
        assert second == 2

    asyncio.run(scenario())


def test_increment_sets_ttl() -> None:
    """Increment: TTL = окно сброса (3600 для ip:otp)."""
    port = MockRateLimitAdapter()
    use_case = IncrementRateLimitUseCase(port)

    async def scenario() -> None:
        await use_case.execute(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        # Проверяем, что TTL установлен (expiry > now).
        key = "rl:ip:otp:1.2.3.4"
        assert key in port._expiry
        assert port._expiry[key] > port._now()

    asyncio.run(scenario())


class FailingPort:
    """Fake-порт, выбрасывающий ProviderUnavailable при increment."""

    async def check_limit(self, input) -> None:
        """Не используется в этом тесте."""

    async def increment(self, input) -> int:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def block(self, input) -> None:
        """Не используется в этом тесте."""

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Не используется в этом тесте."""
        return False

    async def unblock(self, input) -> None:
        """Не используется в этом тесте."""

    async def close(self) -> None:
        """No-op."""


def test_increment_propagates_provider_unavailable() -> None:
    """Хранилище недоступно → ProviderUnavailable."""
    use_case = IncrementRateLimitUseCase(FailingPort())

    async def scenario() -> None:
        try:
            await use_case.execute(IncrementInput(operation="ip:otp", identifier="1.2.3.4"))
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError("ожидался ProviderUnavailable")

    asyncio.run(scenario())
