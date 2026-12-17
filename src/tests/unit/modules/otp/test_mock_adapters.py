"""Unit-тесты MockOtpAdapter, MockSmsAdapter и MockEmailAdapter: поведение в памяти.

Проверяется, что mock-адаптеры соответствуют контрактам OtpPort/SmsPort/EmailPort
и имитируют TTL (правило 7: mock обязателен).
"""

import asyncio

from app.infrastructure.otp.mock_adapter import MockOtpAdapter
from app.infrastructure.otp.mock_email_adapter import MockEmailAdapter
from app.infrastructure.otp.mock_sms_adapter import MockSmsAdapter
from app.modules.otp.code import hash_code
from app.modules.otp.schemas import OtpRecord


def test_mock_adapter_save_load() -> None:
    """save/load: запись сохраняется и читается."""
    adapter = MockOtpAdapter()

    async def scenario() -> None:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        record = OtpRecord(
            code_hash=hash_code("123456"),
            attempts=0,
            max_attempts=5,
            sent_at=now,
            expires_at=now + timedelta(seconds=300),
        )
        await adapter.save(record, "sid-1", "phone", 300)
        got = await adapter.load("sid-1", "phone")
        assert got is not None
        assert got.code_hash == record.code_hash

    asyncio.run(scenario())


def test_mock_adapter_increment_attempts() -> None:
    """increment_attempts: attempts++ в памяти."""
    adapter = MockOtpAdapter()

    async def scenario() -> None:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        record = OtpRecord(
            code_hash=hash_code("123456"),
            attempts=0,
            max_attempts=5,
            sent_at=now,
            expires_at=now + timedelta(seconds=300),
        )
        await adapter.save(record, "sid-1", "phone", 300)
        new_value = await adapter.increment_attempts("sid-1", "phone")
        assert new_value == 1
        got = await adapter.load("sid-1", "phone")
        assert got is not None
        assert got.attempts == 1

    asyncio.run(scenario())


def test_mock_adapter_delete() -> None:
    """delete: запись удаляется."""
    adapter = MockOtpAdapter()

    async def scenario() -> None:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        record = OtpRecord(
            code_hash=hash_code("123456"),
            attempts=0,
            max_attempts=5,
            sent_at=now,
            expires_at=now + timedelta(seconds=300),
        )
        await adapter.save(record, "sid-1", "phone", 300)
        await adapter.delete("sid-1", "phone")
        assert await adapter.load("sid-1", "phone") is None

    asyncio.run(scenario())


def test_mock_adapter_expire_now() -> None:
    """expire_now: принудительное истечение TTL → load возвращает None."""
    adapter = MockOtpAdapter()

    async def scenario() -> None:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        record = OtpRecord(
            code_hash=hash_code("123456"),
            attempts=0,
            max_attempts=5,
            sent_at=now,
            expires_at=now + timedelta(seconds=300),
        )
        await adapter.save(record, "sid-1", "phone", 300)
        adapter.expire_now("sid-1", "phone")
        assert await adapter.load("sid-1", "phone") is None

    asyncio.run(scenario())


def test_mock_sms_adapter_records_sent() -> None:
    """MockSmsAdapter: журнал отправленных SMS."""
    adapter = MockSmsAdapter()

    async def scenario() -> None:
        await adapter.send("+79001234567", "123456")
        assert adapter.sent == [("+79001234567", "123456")]

    asyncio.run(scenario())


def test_mock_email_adapter_records_sent() -> None:
    """MockEmailAdapter: журнал отправленных email (адрес, код)."""
    adapter = MockEmailAdapter()

    async def scenario() -> None:
        await adapter.send("user@example.com", "123456")
        assert adapter.sent == [("user@example.com", "123456")]

    asyncio.run(scenario())


def test_mock_email_adapter_conforms_to_protocol() -> None:
    """MockEmailAdapter соответствует контракту EmailPort."""
    from app.modules.otp.ports import EmailPort

    adapter = MockEmailAdapter()
    assert isinstance(adapter, EmailPort)
