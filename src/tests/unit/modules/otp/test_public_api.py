"""Unit-тесты OtpPublicApi: все методы через MockOtpAdapter/MockSmsAdapter/
MockEmailAdapter.

Проверяется, что Protocol-контракт соответствует реализации и методы
делегирование Use Cases работают (правило 2, 6).
"""

import asyncio

from app.infrastructure.otp.mock_adapter import MockOtpAdapter
from app.infrastructure.otp.mock_email_adapter import MockEmailAdapter
from app.infrastructure.otp.mock_sms_adapter import MockSmsAdapter
from app.modules.otp.public_api import (
    OtpPublicApi,
    OtpPublicApiProtocol,
    create_otp_public_api,
)
from app.modules.otp.schemas import ResendOtpInput, SendOtpInput, VerifyOtpInput


def test_factory_returns_protocol_conformant() -> None:
    """create_otp_public_api() возвращает экземпляр, соответствующий Protocol."""
    api = create_otp_public_api(MockOtpAdapter(), MockSmsAdapter(), MockEmailAdapter())
    assert isinstance(api, OtpPublicApi)
    assert isinstance(api, OtpPublicApiProtocol)


def test_send_and_verify_flow() -> None:
    """Полный поток: send → verify (успех) → запись удалена."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()
    api = create_otp_public_api(port, sms, email)

    async def scenario() -> None:
        # Отправка.
        result = await api.send_otp(
            SendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        assert result.is_ok
        assert len(sms.sent) == 1
        _, code = sms.sent[0]

        # Проверка правильным кодом.
        result = await api.verify_otp(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code=code)
        )
        assert result.is_ok
        assert await port.load("sid-1", "phone") is None

    asyncio.run(scenario())


def test_resend_then_verify_new_code() -> None:
    """resend: новый код, старый недействителен."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()
    api = create_otp_public_api(port, sms, email)

    async def scenario() -> None:
        # Первая отправка.
        await api.send_otp(
            SendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        old_code = sms.sent[0][1]

        # Resend.
        result = await api.resend_otp(
            ResendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        assert result.is_ok
        new_code = sms.sent[1][1]
        assert new_code != old_code

        # Старый код не проходит.
        result = await api.verify_otp(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code=old_code)
        )
        assert result.is_err
        assert result.error.code == "invalid_otp_code"

    asyncio.run(scenario())


def test_verify_wrong_code() -> None:
    """Неверный код → InvalidOtpCode."""
    port = MockOtpAdapter()
    sms = MockSmsAdapter()
    email = MockEmailAdapter()
    api = create_otp_public_api(port, sms, email)

    async def scenario() -> None:
        await api.send_otp(
            SendOtpInput(pre_auth_id="sid-1", channel="phone", destination="+79001234567")
        )
        result = await api.verify_otp(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code="000000")
        )
        assert result.is_err
        assert result.error.code == "invalid_otp_code"

    asyncio.run(scenario())
