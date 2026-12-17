"""Unit-тесты ValkeyPreAuthAdapter: FakeValkey-клиент (in-memory dict), без сети.

Поведение проверяется против контракта PreAuthPort: create/get/update/complete,
шифрование ПДн (Fernet), sliding TTL (EXPIRE на каждое действие).
"""

import asyncio
from typing import Any, cast

import valkey.asyncio as valkey
from app.core.config import Settings
from app.infrastructure.pre_auth.valkey_adapter import (
    KEY_PREFIX,
    SESSION_TTL_SECONDS,
    ValkeyPreAuthAdapter,
)
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.schemas import CreateSessionInput


class FakeValkeyClient:
    """In-memory fake async-клиента Valkey: hash + TTL (expire/expiretime)."""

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

    async def expire(self, key: str, seconds: int) -> bool:
        """Записывает TTL-вызов в журнал."""
        self.expire_calls.append((key, seconds))
        return True

    async def close(self) -> None:
        """Отмечает закрытие клиента."""
        self.closed = True

    async def aclose(self) -> None:
        """Отмечает закрытие клиента (async API valkey>=5.0)."""
        self.closed = True


def _settings() -> Settings:
    """Settings с dev-ключом шифрования и фиктивным DSN (тест не ходит в БД)."""
    return Settings(
        ex_db_url="postgresql+asyncpg://x:x@localhost:5432/x",  # type: ignore[arg-type]
        valkey_url="redis://localhost:6379/0",  # type: ignore[arg-type]
    )


def _adapter(client: FakeValkeyClient) -> ValkeyPreAuthAdapter:
    """Адаптер с fake-клиентом (Settings с dev-ключом Fernet)."""
    return ValkeyPreAuthAdapter(_settings(), client=cast(Any, client))


def test_create_sets_hash_and_ttl() -> None:
    """create: hash с type/step/status/ip/user_agent/created_at + EXPIRE 1800."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        result = await adapter.create(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        assert result.is_ok
        session = result.value
        key = f"{KEY_PREFIX}:{session.pre_auth_id}"
        assert client.store[key]["type"] == "registration"
        assert client.store[key]["step"] == "email"
        assert client.store[key]["status"] == "active"
        assert client.expire_calls == [(key, SESSION_TTL_SECONDS)]

    asyncio.run(scenario())


def test_get_missing_returns_expired() -> None:
    """get по несуществующему ключу → Err(PreAuthExpired) (TTL истёк)."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        result = await adapter.get("missing-id")
        assert result.is_err
        assert result.error.code == "pre_auth_expired"

    asyncio.run(scenario())


def test_update_fields_refreshes_ttl() -> None:
    """update_fields: обновляет step и сбрасывает TTL (sliding)."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        created = await adapter.create(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        sid = created.value.pre_auth_id
        key = f"{KEY_PREFIX}:{sid}"
        result = await adapter.update_fields(sid, {"step": "email_verified"})
        assert result.is_ok
        assert client.store[key]["step"] == "email_verified"
        assert client.expire_calls[-1] == (key, SESSION_TTL_SECONDS)

    asyncio.run(scenario())


def test_update_fields_missing_session_expired() -> None:
    """update_fields по истёкшему ключу → Err(PreAuthExpired)."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        # Ключа нет — хранилище пустое (сессия истекла).
        result = await adapter.update_fields("gone", {"step": "phone"})
        assert result.is_err
        assert result.error.code == "pre_auth_expired"

    asyncio.run(scenario())


def test_complete_marks_completed_and_refreshes_ttl() -> None:
    """complete: status=completed + EXPIRE (sliding)."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        created = await adapter.create(
            CreateSessionInput(type="login", ip="1.2.3.4", user_agent="UA")
        )
        sid = created.value.pre_auth_id
        key = f"{KEY_PREFIX}:{sid}"
        result = await adapter.complete(sid)
        assert result.is_ok
        assert result.value.status == "completed"
        assert client.expire_calls[-1] == (key, SESSION_TTL_SECONDS)

    asyncio.run(scenario())


def test_pii_stored_encrypted_only() -> None:
    """ПДн: в хранилище только email_enc/phone_enc (шифротекст), не открытый вид."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        created = await adapter.create(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        sid = created.value.pre_auth_id
        key = f"{KEY_PREFIX}:{sid}"
        email = "user@example.com"
        result = await adapter.update_fields_enc(
            sid,
            encrypted={"step": "email_verified"},
            plain={"email": email},
        )
        assert result.is_ok, result
        assert result.value.email == email
        # В хранилище: только шифротекст.
        assert client.store[key]["email_enc"] != email
        assert "email" not in client.store[key]
        # При чтении расшифровка возвращает открытый email.
        got = await adapter.get(sid)
        assert got.is_ok
        assert got.value.email == email

    asyncio.run(scenario())


def test_get_invalid_token_returns_encryption_error() -> None:
    """Повреждённый шифротекст → Err(EncryptionError)."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        created = await adapter.create(
            CreateSessionInput(type="registration", ip="1.2.3.4", user_agent="UA")
        )
        sid = created.value.pre_auth_id
        key = f"{KEY_PREFIX}:{sid}"
        client.store[key]["email_enc"] = "not-a-fernet-token"
        result = await adapter.get(sid)
        assert result.is_err
        assert isinstance(result.error, PreAuthError)
        assert result.error.code == "pre_auth_encryption_error"

    asyncio.run(scenario())


def test_close_closes_client() -> None:
    """close: закрывает клиент Valkey."""
    client = FakeValkeyClient()
    adapter = _adapter(client)

    async def scenario() -> None:
        await adapter.close()
        assert client.closed

    asyncio.run(scenario())


def test_async_client_factory_signature() -> None:
    """Адаптер по умолчанию создаёт async-клиент из VALKEY_URL (типизация)."""
    adapter = ValkeyPreAuthAdapter(_settings())
    assert isinstance(adapter._client, valkey.Valkey)
