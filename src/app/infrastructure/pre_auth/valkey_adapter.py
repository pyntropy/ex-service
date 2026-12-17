"""Боевой адаптер Valkey для anonymous-сессий pre_auth (D-4).

Реализует PreAuthPort: hash на каждый pre_auth_id, sliding TTL (EXPIRE на
каждое действие), шифрование ПДн (Fernet). Выбирается в composition root
(main.py) — модуль не импортирует infrastructure напрямую (правило 7).

Valkey-клиент — async (valkey.asyncio.Valkey), так как весь сервис async.
"""

from datetime import UTC, datetime
from typing import Any, cast

import structlog
import uuid6
import valkey.asyncio as valkey
from app.core.config import Settings
from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import (
    EncryptionError,
    PreAuthError,
    PreAuthExpired,
    ProviderUnavailable,
)
from app.modules.pre_auth.schemas import CreateSessionInput, PreAuthSession
from valkey.exceptions import ValkeyError

logger = structlog.get_logger()

SESSION_TTL_SECONDS = 1800  # 30 минут (sliding)
KEY_PREFIX = "pre_auth"
"""Префикс ключа Valkey: pre_auth:{pre_auth_id}."""


async def _await_valkey(result: Any) -> Any:
    """Await-обёртка для команд valkey.asyncio.

    valkey типизирует команды как Union[Awaitable[X], X] — pyright не может
    определить, является ли результат корутиной. Приводим к Any и await'им
    явно (runtime всегда возвращает coroutine в async-клиенте).
    """
    return await cast(Any, result)


class ValkeyPreAuthAdapter:
    """Реализация PreAuthPort через Valkey (hash + EXPIRE)."""

    def __init__(self, settings: Settings, client: valkey.Valkey | None = None) -> None:
        """Сохраняет настройки и создаёт клиент Valkey (если не передан).

        Args:
            settings: настройки приложения (VALKEY_URL, PRE_AUTH_ENCRYPTION_KEY).
            client: готовый Valkey-клиент (для тестов через fakeredis или mock).
        """
        self._settings = settings
        self._client = client or valkey.Valkey.from_url(
            settings.valkey_url.get_secret_value(),
            decode_responses=True,
        )
        self._fernet = self._build_fernet()

    def _build_fernet(self):
        """Создаёт Fernet-шифр из ключа настроек; None если ключ не задан."""
        if self._settings.pre_auth_encryption_key is None:
            return None
        from cryptography.fernet import Fernet

        key = self._settings.pre_auth_encryption_key.get_secret_value()
        return Fernet(key.encode())

    def _encrypt(self, value: str) -> str:
        """Шифрует строку ПДн (Fernet)."""
        if self._fernet is None:
            raise EncryptionError()
        return self._fernet.encrypt(value.encode()).decode()

    def _decrypt(self, value: str) -> str:
        """Расшифровывает строку ПДн (Fernet).

        Raises:
            EncryptionError: ключ не задан или токен повреждён/чужой.
        """
        if self._fernet is None:
            raise EncryptionError()
        from cryptography.fernet import InvalidToken

        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise EncryptionError() from exc

    @staticmethod
    def _key(pre_auth_id: str) -> str:
        """Ключ Valkey для сессии."""
        return f"{KEY_PREFIX}:{pre_auth_id}"

    @staticmethod
    def _to_session(pre_auth_id: str, data: dict[str, str]) -> PreAuthSession:
        """Маппит hash из Valkey в PreAuthSession (ПДн уже расшифрованы)."""
        return PreAuthSession(
            pre_auth_id=pre_auth_id,
            type=data["type"],  # type: ignore[arg-type]
            step=data["step"],
            status=data["status"],  # type: ignore[arg-type]
            ip=data.get("ip", ""),
            user_agent=data.get("user_agent", ""),
            created_at=datetime.fromisoformat(data["created_at"]),
            email=data.get("email"),
            phone=data.get("phone"),
            login_hash=data.get("login_hash"),
            keycloak_sid=data.get("keycloak_sid"),
        )

    async def create(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
        """Создаёт сессию: hash + TTL 30 мин.

        Args:
            input: тип сессии, IP, User-Agent, опционально login_hash/keycloak_sid.

        Returns:
            Ok(PreAuthSession) при успехе; Err(ProviderUnavailable) если Valkey
            недоступен.
        """
        pre_auth_id = str(uuid6.uuid7())
        initial_step = "email" if input.type == "registration" else "otp_pending"
        now = datetime.now(UTC)
        data: dict[str, str] = {
            "type": input.type,
            "step": initial_step,
            "status": "active",
            "ip": input.ip,
            "user_agent": input.user_agent,
            "created_at": now.isoformat(),
        }
        if input.login_hash is not None:
            data["login_hash"] = input.login_hash
        if input.keycloak_sid is not None:
            data["keycloak_sid"] = input.keycloak_sid

        try:
            await _await_valkey(self._client.hset(self._key(pre_auth_id), mapping=data))
            await _await_valkey(self._client.expire(self._key(pre_auth_id), SESSION_TTL_SECONDS))
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="create")
            return Err(ProviderUnavailable())

        logger.info("pre_auth_session_created", pre_auth_id=pre_auth_id, type=input.type)
        return Ok(
            PreAuthSession(
                pre_auth_id=pre_auth_id,
                type=input.type,
                step=initial_step,
                status="active",
                ip=input.ip,
                user_agent=input.user_agent,
                created_at=now,
                login_hash=input.login_hash,
                keycloak_sid=input.keycloak_sid,
            )
        )

    async def get(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Читает сессию: hgetall + расшифровка ПДн (email_enc/phone_enc).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если ключ отсутствует
            (TTL истёк); Err(EncryptionError) при ошибке расшифровки;
            Err(ProviderUnavailable) если Valkey недоступен.
        """
        try:
            data = cast(dict, await _await_valkey(self._client.hgetall(self._key(pre_auth_id))))
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="get")
            return Err(ProviderUnavailable())

        if not data:
            return Err(PreAuthExpired())

        try:
            if "email_enc" in data:
                data["email"] = self._decrypt(data.pop("email_enc"))
            if "phone_enc" in data:
                data["phone"] = self._decrypt(data.pop("phone_enc"))
        except EncryptionError:
            logger.warning("pre_auth_decryption_failed", pre_auth_id=pre_auth_id)
            return Err(EncryptionError())

        return Ok(self._to_session(pre_auth_id, data))

    async def update_fields(
        self, pre_auth_id: str, fields: dict[str, str]
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля (step, status и т.п.) + sliding TTL.

        Args:
            pre_auth_id: идентификатор сессии.
            fields: поля для обновления (например, {"step": "email_verified"}).

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия истекла;
            Err(ProviderUnavailable) если Valkey недоступен.
        """
        try:
            await _await_valkey(self._client.hset(self._key(pre_auth_id), mapping=fields))
            await _await_valkey(self._client.expire(self._key(pre_auth_id), SESSION_TTL_SECONDS))
            data = cast(dict, await _await_valkey(self._client.hgetall(self._key(pre_auth_id))))
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="update_fields")
            return Err(ProviderUnavailable())

        if not data or "type" not in data:
            # Ключ отсутствует (TTL истёк) или hset создал partial-hash на пустом ключе.
            return Err(PreAuthExpired())
        return Ok(self._to_session(pre_auth_id, data))

    async def update_fields_enc(
        self,
        pre_auth_id: str,
        encrypted: dict[str, str],
        plain: dict[str, str | None],
    ) -> Result[PreAuthSession, PreAuthError]:
        """Шифрует ПДн (Fernet), записывает в hash + обновляет TTL.

        Открытые значения (plain: email/phone) шифруются внутри адаптера —
        в Valkey попадает только шифротекст (email_enc/phone_enc).

        Args:
            pre_auth_id: идентификатор сессии.
            encrypted: поля для записи без шифрования (например, {"step": ...}).
            plain: открытые ПДн ({"email": ..., "phone": ...}) — шифруются.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия истекла;
            Err(EncryptionError) при ошибке шифрования;
            Err(ProviderUnavailable) если Valkey недоступен.
        """
        try:
            fields = dict(encrypted)
            email = plain.get("email")
            phone = plain.get("phone")
            if email is not None:
                fields["email_enc"] = self._encrypt(email)
            if phone is not None:
                fields["phone_enc"] = self._encrypt(phone)
            await _await_valkey(self._client.hset(self._key(pre_auth_id), mapping=fields))
            await _await_valkey(self._client.expire(self._key(pre_auth_id), SESSION_TTL_SECONDS))
        except EncryptionError:
            logger.warning("pre_auth_encryption_failed", pre_auth_id=pre_auth_id)
            return Err(EncryptionError())
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="update_fields_enc")
            return Err(ProviderUnavailable())

        result = await self.get(pre_auth_id)
        if result.is_err:
            return Err(result.error)
        return Ok(result.value)

    async def complete(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию completed + sliding TTL.

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия истекла.
        """
        return await self.update_fields(pre_auth_id, {"status": "completed"})

    async def fail(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию failed + sliding TTL.

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если сессия истекла.
        """
        return await self.update_fields(pre_auth_id, {"status": "failed"})

    async def close(self) -> None:
        """Закрывает клиент Valkey (вызывается composition root при остановке)."""
        await self._client.aclose()
