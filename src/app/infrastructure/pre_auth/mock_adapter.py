"""Mock-адаптер Valkey для anonymous-сессий pre_auth: in-memory для тестов.

Реализует PreAuthPort без сети: хранит сессии в dict, имитирует TTL
(手动手动 ускорение через expire_now). Поведение совпадает с боевым
адаптером: те же состояния, те же ошибки (правило 7: mock обязателен).
"""

from datetime import UTC, datetime

from app.core.result import Err, Ok, Result
from app.modules.pre_auth.errors import PreAuthError, PreAuthExpired
from app.modules.pre_auth.schemas import CreateSessionInput, PreAuthSession


class MockPreAuthAdapter:
    """Реализация PreAuthPort в памяти: dict вместо Valkey, ручной TTL."""

    def __init__(self, ttl_seconds: int = 1800) -> None:
        """Сохраняет TTL и инициализирует хранилище.

        Args:
            ttl_seconds: TTL сессии в секундах (по умолчанию 30 мин).
        """
        self._ttl = ttl_seconds
        self._store: dict[str, dict[str, str]] = {}
        self._expiry: dict[str, float] = {}

    def _now(self) -> float:
        """Текущее время (для имитации TTL)."""
        return datetime.now(UTC).timestamp()

    def _is_expired(self, pre_auth_id: str) -> bool:
        """Проверяет, истёк ли TTL сессии."""
        expiry = self._expiry.get(pre_auth_id)
        return expiry is not None and self._now() >= expiry

    def expire_now(self, pre_auth_id: str) -> None:
        """Принудительно истечкает TTL сессии (для тестов)."""
        self._expiry[pre_auth_id] = self._now() - 1

    async def create(self, input: CreateSessionInput) -> Result[PreAuthSession, PreAuthError]:
        """Создаёт сессию в памяти с TTL.

        Args:
            input: тип сессии, IP, User-Agent, опционально login_hash/keycloak_sid.

        Returns:
            Ok(PreAuthSession) при успехе.
        """
        import uuid6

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

        self._store[pre_auth_id] = data
        self._expiry[pre_auth_id] = self._now() + self._ttl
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
        """Читает сессию из памяти; истёкшая → Err(PreAuthExpired).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если истекла.
        """
        if self._is_expired(pre_auth_id) or pre_auth_id not in self._store:
            return Err(PreAuthExpired())
        data = self._store[pre_auth_id]
        return Ok(
            PreAuthSession(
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
        )

    async def update_fields(
        self, pre_auth_id: str, fields: dict[str, str]
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля в памяти + сбрасывает TTL.

        Args:
            pre_auth_id: идентификатор сессии.
            fields: поля для обновления.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если истекла.
        """
        if self._is_expired(pre_auth_id) or pre_auth_id not in self._store:
            return Err(PreAuthExpired())
        self._store[pre_auth_id].update(fields)
        self._expiry[pre_auth_id] = self._now() + self._ttl
        return await self.get(pre_auth_id)

    async def update_fields_enc(
        self,
        pre_auth_id: str,
        encrypted: dict[str, str],
        plain: dict[str, str | None],
    ) -> Result[PreAuthSession, PreAuthError]:
        """Обновляет поля: encrypted — без шифрования, plain (ПДн) — шифруются.

        В mock-адаптере шифрование не выполняется: plain-поля (email/phone)
        записываются как есть; encrypted-поля (например, {"step": ...}) —
        записываются напрямую.

        Args:
            pre_auth_id: идентификатор сессии.
            encrypted: поля для записи без шифрования (например, {"step": ...}).
            plain: открытые ПДн ({"email": ..., "phone": ...}).

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если истекла.
        """
        if self._is_expired(pre_auth_id) or pre_auth_id not in self._store:
            return Err(PreAuthExpired())
        self._store[pre_auth_id].update(encrypted)
        for key, value in plain.items():
            if value is not None:
                self._store[pre_auth_id][key] = value
        self._expiry[pre_auth_id] = self._now() + self._ttl
        return await self.get(pre_auth_id)

    async def complete(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию completed.

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если истекла.
        """
        return await self.update_fields(pre_auth_id, {"status": "completed"})

    async def fail(self, pre_auth_id: str) -> Result[PreAuthSession, PreAuthError]:
        """Помечает сессию failed.

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Ok(PreAuthSession) при успехе; Err(PreAuthExpired) если истекла.
        """
        return await self.update_fields(pre_auth_id, {"status": "failed"})

    async def close(self) -> None:
        """No-op: в памяти закрывать нечего."""
