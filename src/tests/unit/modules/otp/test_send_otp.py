"""Unit-тесты SendOtpUseCase: MockOtpAdapter + MockSmsAdapter + MockEmailAdapter.

Проверяются: успех для phone-канала (SMS отправлен), email-канал (email
отправлен через MockEmailAdapter), ProviderUnavailable при недоступном
хранилище или шлюзе (SMS/email).
"""

import asyncio

from app.infrastructure.otp.mock_adapter import MockOtpAdapter
from app.infrastructure.otp.mock_email_adapter import MockEmailAdapter
from app.infrastructure.otp.mock_sms_adapter import MockSmsAdapter
from app.modules.otp.errors import ProviderUnavailable
from app.modules.otp.schemas import SendOtpInput
from app.modules.otp.use_cases.send_otp import SendOtpUseCase


class FailingPort:
    """Fake-порт, выбрасывающий ProviderUnavailable при save."""

    async def save(self, record, pre_auth_id: str, channel: str, ttl_seconds: int) -> None:
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def load(self, pre_auth_id: str, channel: str):
        """Не используется в этом тесте."""
        return None

    async def increment_attempts(self, pre_auth_id: str, channel: str) -> int:
        """Не используется в этом тесте."""
        return 0

    async def delete(self, pre_auth_id: str, channel: str) -> None:
        """Не используется в этом тесте."""
        return None


def test_send_phone_channel_sends_sms() -> None:
    """phone-канал: код сохранён, SMS отправлен (mock)."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()

    async def scenario() -> None:
        use_case = SendOtpUseCase(port, sms, email)
        result = await use_case.execute(
            SendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        assert result.is_ok
        assert len(sms.sent) == 1
        phone, code = sms.sent[0]
        assert phone == "+79001234567"
        assert len(code) == 6 and code.isdigit()
        assert email.sent == []  # email-порт не дёргается на phone-канале

    asyncio.run(scenario())


def test_send_email_channel_sends_email() -> None:
    """email-канал: код сохранён, email отправлен (MockEmailAdapter)."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()

    async def scenario() -> None:
        use_case = SendOtpUseCase(port, sms, email)
        result = await use_case.execute(
            SendOtpInput(pre_auth_id="sid-1", channel="email", destination="user@example.com")
        )
        assert result.is_ok
        assert sms.sent == []  # SMS-порт не дёргается на email-канале
        assert len(email.sent) == 1
        address, code = email.sent[0]
        assert address == "user@example.com"
        assert len(code) == 6 and code.isdigit()

    asyncio.run(scenario())


def test_send_propagates_provider_unavailable() -> None:
    """Хранилище недоступно → Err(ProviderUnavailable)."""
    sms = MockSmsAdapter()
    email = MockEmailAdapter()

    async def scenario() -> None:
        use_case = SendOtpUseCase(FailingPort(), sms, email)
        result = await use_case.execute(
            SendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        assert result.is_err
        assert result.error.code == "otp_provider_unavailable"

    asyncio.run(scenario())


def test_send_sms_failure_returns_err() -> None:
    """SMS-шлюз недоступен → Err(ProviderUnavailable)."""

    class FailingSms:
        """Fake-порт, выбрасывающий ProviderUnavailable при send."""

        async def send(self, phone: str, code: str) -> None:
            raise ProviderUnavailable()

    port = MockOtpAdapter()
    email = MockEmailAdapter()

    async def scenario() -> None:
        use_case = SendOtpUseCase(port, FailingSms(), email)
        result = await use_case.execute(
            SendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        assert result.is_err
        assert result.error.code == "otp_provider_unavailable"

    asyncio.run(scenario())


def test_send_email_failure_returns_err() -> None:
    """Email-шлюз недоступен → Err(ProviderUnavailable)."""

    class FailingEmail:
        """Fake-порт, выбрасывающий ProviderUnavailable при send."""

        async def send(self, email: str, code: str) -> None:
            raise ProviderUnavailable()

    port = MockOtpAdapter()
    sms = MockSmsAdapter()

    async def scenario() -> None:
        use_case = SendOtpUseCase(port, sms, FailingEmail())
        result = await use_case.execute(
            SendOtpInput(pre_auth_id="sid-1", channel="email", destination="user@example.com")
        )
        assert result.is_err
        assert result.error.code == "otp_provider_unavailable"

    asyncio.run(scenario())
