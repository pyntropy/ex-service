"""Unit-тесты ValkeyOtpAdapter: FakeValkey-клиент (in-memory dict), без сети.

Поведение проверяется против контракта OtpPort: save/load/increment_attempts/
delete; argon2id-хеш; TTL 5 мин (жёсткий); открытые коды не хранятся.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from app.infrastructure.otp.valkey_adapter import ValkeyOtpAdapter
from app.modules.otp.code import hash_code, verify_code
from app.modules.otp.errors import ProviderUnavailable
from app.modules.otp.schemas import OtpRecord


class FakeValkeyClient:
    """In-memory fake async-клиента Valkey: hash + TTL (expire) + hincrby/delete."""

    def __init__(self) -> None:
        """Инициализирует пустое хранилище и журнал expire-вызовов."""
        self.store: dict[str, dict[str, str]] = {}
        self.expire_calls: list[tuple[str, int]] = []
        self.closed = False

    async def hset(self, key: str, mapping: dict[str, str]) -> int:
        """Записывает hash-поля; возвращает 1 (ключ создан)."""
        self.store.setdefault(key, {}).update(mapping)
        return 1

    async def hgetall(self, key: str) -> dict[str, str]:
        """Читает весь hash; пустой dict если ключа нет."""
        return dict(self.store.get(key, {}))

    async def hincrby(self, key: str, field: str, amount: int) -> int:
        """Инкрементирует числовое поле hash."""
        value = int(self.store.get(key, {}).get(field, "0")) + amount
        self.store.setdefault(key, {})[field] = str(value)
        return value

    async def expire(self, key: str, seconds: int) -> bool:
        """Записывает TTL-вызов в журнал."""
        self.expire_calls.append((key, seconds))
        return True

    async def delete(self, key: str) -> int:
        """Удаляет ключ; возвращает 1 если ключ существовал."""
        return 1 if self.store.pop(key, None) is not None else 0

    async def aclose(self) -> None:
        """Отмечает закрытие клиента (async API valkey>=5.0)."""
        self.closed = True


def _record() -> OtpRecord:
    """Фиктивная OTP-запись для тестов."""
    now = datetime.now(UTC)
    return OtpRecord(
        code_hash=hash_code("123456"),
        attempts=0,
        max_attempts=5,
        sent_at=now,
        expires_at=now + timedelta(seconds=300),
    )


def test_save_writes_hash_and_ttl() -> None:
    """save: hash с code_hash/attempts/max_attempts/sent_at/expires_at + EXPIRE 300."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        record = _record()
        await adapter.save(record, "sid-1", "phone", 300)
        key = "otp:sid-1:phone"
        assert client.store[key]["code_hash"] == record.code_hash
        assert client.store[key]["attempts"] == "0"
        assert client.store[key]["max_attempts"] == "5"
        assert client.expire_calls == [(key, 300)]

    asyncio.run(scenario())


def test_load_returns_record() -> None:
    """load: возвращает OtpRecord по ключу."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        record = _record()
        await adapter.save(record, "sid-1", "phone", 300)
        got = await adapter.load("sid-1", "phone")
        assert got is not None
        assert got.code_hash == record.code_hash
        assert got.attempts == 0
        assert got.max_attempts == 5

    asyncio.run(scenario())


def test_load_missing_returns_none() -> None:
    """load по несуществующему ключу → None (TTL истёк)."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        got = await adapter.load("missing", "phone")
        assert got is None

    asyncio.run(scenario())


def test_increment_attempts() -> None:
    """increment_attempts: HINCRBY attempts на 1."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        record = _record()
        await adapter.save(record, "sid-1", "phone", 300)
        new_value = await adapter.increment_attempts("sid-1", "phone")
        assert new_value == 1
        assert client.store["otp:sid-1:phone"]["attempts"] == "1"

    asyncio.run(scenario())


def test_delete_removes_key() -> None:
    """delete: удаляет ключ из хранилища."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        record = _record()
        await adapter.save(record, "sid-1", "phone", 300)
        await adapter.delete("sid-1", "phone")
        assert "otp:sid-1:phone" not in client.store

    asyncio.run(scenario())


def test_open_code_not_stored() -> None:
    """Открытый код НЕ хранится: в хранилище только argon2id-хеш."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        record = _record()
        await adapter.save(record, "sid-1", "phone", 300)
        stored = client.store["otp:sid-1:phone"]
        assert stored["code_hash"] != "123456"
        assert verify_code(stored["code_hash"], "123456")

    asyncio.run(scenario())


def test_close_closes_client() -> None:
    """close: закрывает клиент Valkey."""
    client = FakeValkeyClient()
    adapter = ValkeyOtpAdapter(client)  # type: ignore[arg-type]

    async def scenario() -> None:
        await adapter.close()
        assert client.closed

    asyncio.run(scenario())


def test_valkey_error_raises_provider_unavailable() -> None:
    """ValkeyError из хранилища → ProviderUnavailable (fail-closed)."""

    class BrokenClient:
        """Клиент, выбрасывающий ValkeyError на любую команду."""

        async def hset(self, key: str, mapping: dict[str, str]) -> int:
            from valkey.exceptions import ValkeyError

            raise ValkeyError("connection lost")

        async def expire(self, key: str, seconds: int) -> bool:
            return True

    adapter = ValkeyOtpAdapter(BrokenClient())  # type: ignore[arg-type]

    async def scenario() -> None:
        try:
            await adapter.save(_record(), "sid-1", "phone", 300)
        except ProviderUnavailable:
            pass
        else:
            raise AssertionError("ожидался ProviderUnavailable")

    asyncio.run(scenario())
