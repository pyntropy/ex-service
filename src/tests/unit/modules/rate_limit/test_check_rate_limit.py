"""Unit-тесты CheckRateLimitUseCase: MockRateLimitAdapter, без БД и HTTP (правило 13).

Проверяются: лимит не превышен, превышен (RateLimitExceeded),
IpBlocked/AccountLocked при блокировке, ProviderUnavailable при недоступном Valkey.
"""

import asyncio

from app.infrastructure.rate_limit.mock_adapter import MockRateLimitAdapter
from app.modules.rate_limit.errors import (
    AccountLocked,
    IpBlocked,
    ProviderUnavailable,
    RateLimitExceeded,
)
from app.modules.rate_limit.schemas import BlockInput, CheckLimitInput, IncrementInput
from app.modules.rate_limit.use_cases.check_rate_limit import CheckRateLimitUseCase


def test_check_limit_ok_when_below_threshold() -> None:
    """Лимит не превышен: счётчик < порога → Ok (без исключения)."""
    port = MockRateLimitAdapter()
    use_case = CheckRateLimitUseCase(port)

    async def scenario() -> None:
        # Инкрементим 2 раза (порог ip:flows = 5).
        await port.increment(IncrementInput(operation="ip:flows", identifier="1.2.3.4"))
        await port.increment(IncrementInput(operation="ip:flows", identifier="1.2.3.4"))
        await use_case.execute(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))

    asyncio.run(scenario())


def test_check_limit_exceeded() -> None:
    """Лимит превышен: счётчик = порога → RateLimitExceeded."""
    port = MockRateLimitAdapter()
    use_case = CheckRateLimitUseCase(port)

    async def scenario() -> None:
        # Доводим до порога (5 для ip:flows).
        for _ in range(5):
            await port.increment(IncrementInput(operation="ip:flows", identifier="1.2.3.4"))
        try:
            await use_case.execute(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        except RateLimitExceeded:
            pass
        else:
            raise AssertionError("ожидался RateLimitExceeded")

    asyncio.run(scenario())


def test_check_limit_ip_blocked() -> None:
    """IP заблокирован → IpBlocked."""
    port = MockRateLimitAdapter()
    use_case = CheckRateLimitUseCase(port)

    async def scenario() -> None:
        await port.block(BlockInput(scope="ip", identifier="1.2.3.4", duration=3600, reason="test"))
        try:
            await use_case.execute(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        except IpBlocked:
            pass
        else:
            raise AssertionError("ожидался IpBlocked")

    asyncio.run(scenario())


def test_check_limit_account_locked() -> None:
    """Учётка заблокирована → AccountLocked."""
    port = MockRateLimitAdapter()
    use_case = CheckRateLimitUseCase(port)

    async def scenario() -> None:
        await port.block(
            BlockInput(scope="acct", identifier="hmac-login", duration=3600, reason="test")
        )
        try:
            await use_case.execute(CheckLimitInput(operation="acct", identifier="hmac-login"))
        except AccountLocked:
            pass
        else:
            raise AssertionError("ожидался AccountLocked")

    asyncio.run(scenario())


class FailingPort:
    """Fake-порт, выбрасывающий ProviderUnavailable при check_limit."""

    async def check_limit(self, input) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def increment(self, input) -> int:
        """Не используется в этом тесте."""
        return 0

    async def block(self, input) -> None:
        """Не используется в этом тесте."""

    async def is_blocked(self, scope: str, identifier: str) -> bool:
        """Не используется в этом тесте."""
        return False

    async def unblock(self, input) -> None:
        """Не используется в этом тесте."""

    async def close(self) -> None:
        """No-op."""


def test_check_limit_propagates_provider_unavailable() -> None:
    """Хранилище недоступно → ProviderUnavailable."""
    use_case = CheckRateLimitUseCase(FailingPort())

    async def scenario() -> None:
        try:
            await use_case.execute(CheckLimitInput(operation="ip:flows", identifier="1.2.3.4"))
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError("ожидался ProviderUnavailable")

    asyncio.run(scenario())
