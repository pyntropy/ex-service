"""Unit-тесты VerifyOtpUseCase: MockOtpAdapter, без БД и HTTP (правило 13).

Проверяются: успех (запись удалена), неверный код (attempts++), лимит попыток,
истёкший код, ProviderUnavailable при недоступном хранилище.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.infrastructure.otp.mock_adapter import MockOtpAdapter
from app.modules.otp.code import hash_code
from app.modules.otp.errors import ProviderUnavailable
from app.modules.otp.schemas import OtpRecord, VerifyOtpInput
from app.modules.otp.use_cases.verify_otp import VerifyOtpUseCase


def _seed(port: MockOtpAdapter, code: str = "123456") -> None:
    """Создаёт OTP-запись с заданным кодом (напрямую через порт)."""
    now = datetime.now(UTC)
    record = OtpRecord(
        code_hash=hash_code(code),
        attempts=0,
        max_attempts=5,
        sent_at=now,
        expires_at=now + timedelta(seconds=300),
    )

    async def scenario() -> None:
        await port.save(record, "sid-1", "phone", 300)

    asyncio.run(scenario())


def test_verify_success_deletes_record() -> None:
    """Успешная проверка: запись удалена из хранилища."""
    port = MockOtpAdapter()
    _seed(port)

    async def scenario() -> None:
        use_case = VerifyOtpUseCase(port)
        result = await use_case.execute(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code="123456")
        )
        assert result.is_ok
        # Запись удалена.
        assert await port.load("sid-1", "phone") is None

    asyncio.run(scenario())


def test_verify_wrong_code_increments_attempts() -> None:
    """Неверный код: attempts++.

    Примечание: в Valkey-адаптере HINCRBY атомарен; в mock-адаптере —
    прямая запись. Проверка: после провала attempts=1.
    """
    port = MockOtpAdapter()
    _seed(port)

    async def scenario() -> None:
        use_case = VerifyOtpUseCase(port)
        result = await use_case.execute(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code="000000")
        )
        assert result.is_err
        assert result.error.code == "invalid_otp_code"
        record = await port.load("sid-1", "phone")
        assert record is not None
        assert record.attempts == 1

    asyncio.run(scenario())


def test_verify_max_attempts_exceeded() -> None:
    """Исчерпан лимит попыток → MaxAttemptsExceeded."""
    port = MockOtpAdapter()
    _seed(port)

    async def scenario() -> None:
        # Доводим attempts до лимита.
        for _ in range(5):
            await port.increment_attempts("sid-1", "phone")
        use_case = VerifyOtpUseCase(port)
        result = await use_case.execute(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code="123456")
        )
        assert result.is_err
        assert result.error.code == "max_attempts_exceeded"

    asyncio.run(scenario())


def test_verify_expired_code() -> None:
    """Истёкший код (TTL) → OtpExpired."""
    port = MockOtpAdapter()
    _seed(port)
    port.expire_now("sid-1", "phone")

    async def scenario() -> None:
        use_case = VerifyOtpUseCase(port)
        result = await use_case.execute(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code="123456")
        )
        assert result.is_err
        assert result.error.code == "otp_expired"

    asyncio.run(scenario())


def test_verify_missing_record_expired() -> None:
    """Отсутствующая запись → OtpExpired."""
    port = MockOtpAdapter()

    async def scenario() -> None:
        use_case = VerifyOtpUseCase(port)
        result = await use_case.execute(
            VerifyOtpInput(pre_auth_id="missing", channel="phone", code="123456")
        )
        assert result.is_err
        assert result.error.code == "otp_expired"

    asyncio.run(scenario())


class FailingPort:
    """Fake-порт, выбрасывающий ProviderUnavailable при load."""

    async def save(self, record, pre_auth_id: str, channel: str, ttl_seconds: int) -> None:
        """Не используется в этом тесте."""

    async def load(self, pre_auth_id: str, channel: str):
        """Выбрасывает ProviderUnavailable."""
        raise ProviderUnavailable()

    async def increment_attempts(self, pre_auth_id: str, channel: str) -> int:
        """Не используется в этом тесте."""
        return 0

    async def delete(self, pre_auth_id: str, channel: str) -> None:
        """Не используется в этом тесте."""

    async def close(self) -> None:
        """No-op."""


def test_verify_propagates_provider_unavailable() -> None:
    """Хранилище недоступно → Err(ProviderUnavailable)."""

    async def scenario() -> None:
        use_case = VerifyOtpUseCase(FailingPort())
        result = await use_case.execute(
            VerifyOtpInput(pre_auth_id="sid-1", channel="phone", code="123456")
        )
        assert result.is_err
        assert result.error.code == "otp_provider_unavailable"

    asyncio.run(scenario())
