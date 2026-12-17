"""Unit-тесты ResendOtpUseCase: MockOtpAdapter + MockSmsAdapter + MockEmailAdapter.

Проверяются: успех (перезапись записи, attempts=0), старый код недействителен,
email-канал при resend отправляет через MockEmailAdapter.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.infrastructure.otp.mock_adapter import MockOtpAdapter
from app.infrastructure.otp.mock_email_adapter import MockEmailAdapter
from app.infrastructure.otp.mock_sms_adapter import MockSmsAdapter
from app.modules.otp.code import hash_code, verify_code
from app.modules.otp.schemas import OtpRecord, ResendOtpInput
from app.modules.otp.use_cases.resend_otp import ResendOtpUseCase


def _old_record() -> OtpRecord:
    """Старая OTP-запись (код 111111)."""
    now = datetime.now(UTC)
    return OtpRecord(
        code_hash=hash_code("111111"),
        attempts=2,
        max_attempts=5,
        sent_at=now - timedelta(minutes=10),
        expires_at=now + timedelta(minutes=5),
    )


def test_resend_overwrites_record() -> None:
    """resend: новая запись (attempts=0, новый код), старый код недействителен."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()

    async def scenario() -> None:
        # Старая запись.
        await port.save(_old_record(), "sid-1", "phone", 300)
        old_record = await port.load("sid-1", "phone")
        assert old_record is not None
        old_hash = old_record.code_hash

        use_case = ResendOtpUseCase(port, sms, email)
        result = await use_case.execute(
            ResendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        assert result.is_ok

        new_record = await port.load("sid-1", "phone")
        assert new_record is not None
        assert new_record.code_hash != old_hash
        assert new_record.attempts == 0
        # Старый код больше не проходит.
        assert not verify_code(new_record.code_hash, "111111")
        # Новый код отправлен.
        assert len(sms.sent) == 1

    asyncio.run(scenario())


def test_resend_email_channel_sends_email() -> None:
    """email-канал при resend: email отправлен через MockEmailAdapter."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()

    async def scenario() -> None:
        use_case = ResendOtpUseCase(port, sms, email)
        result = await use_case.execute(
            ResendOtpInput(pre_auth_id="sid-1", channel="email", destination="user@example.com")
        )
        assert result.is_ok
        assert sms.sent == []  # SMS-порт не дёргается на email-канале
        assert len(email.sent) == 1
        address, code = email.sent[0]
        assert address == "user@example.com"
        assert len(code) == 6 and code.isdigit()

    asyncio.run(scenario())
