"""Mock-адаптер Valkey для OTP-записей: in-memory для тестов.

Реализует OtpPort без сети: хранит записи в dict, имитирует TTL
(ручное истечение через expire_now). Поведение совпадает с боевым
адаптером: те же состояния, те же ошибки (правило 7: mock обязателен).
"""

from datetime import datetime

from app.modules.otp.schemas import OtpRecord


class MockOtpAdapter:
    """Реализация OtpPort в памяти: dict вместо Valkey, ручной TTL."""

    def __init__(self) -> None:
        """Инициализирует хранилище."""
        self._store: dict[str, OtpRecord] = {}
        self._expiry: dict[str, float] = {}

    @staticmethod
    def _key(pre_auth_id: str, channel: str) -> str:
        """Ключ хранилища для OTP-записи."""
        return f"otp:{pre_auth_id}:{channel}"

    def _now(self) -> float:
        """Текущее время (для имитации TTL)."""
        return datetime.now().timestamp()

    def expire_now(self, pre_auth_id: str, channel: str) -> None:
        """Принудительно истечкает TTL записи (для тестов).

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).
        """
        self._expiry[self._key(pre_auth_id, channel)] = self._now() - 1

    async def save(
        self, record: OtpRecord, pre_auth_id: str, channel: str, ttl_seconds: int
    ) -> None:
        """Сохраняет запись в память + TTL.

        Args:
            record: OTP-запись.
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).
            ttl_seconds: TTL в секундах.
        """
        key = self._key(pre_auth_id, channel)
        self._store[key] = record
        self._expiry[key] = self._now() + ttl_seconds

    async def load(self, pre_auth_id: str, channel: str) -> OtpRecord | None:
        """Читает запись из памяти; истёкшая → None.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Returns:
            OtpRecord или None, если ключ отсутствует (TTL истёк).
        """
        key = self._key(pre_auth_id, channel)
        expiry = self._expiry.get(key)
        if expiry is not None and self._now() >= expiry:
            return None
        return self._store.get(key)

    async def increment_attempts(self, pre_auth_id: str, channel: str) -> int:
        """Инкрементирует attempts в памяти.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Returns:
            новое значение attempts.
        """
        key = self._key(pre_auth_id, channel)
        record = self._store.get(key)
        if record is None:
            return 0
        self._store[key] = OtpRecord(
            code_hash=record.code_hash,
            attempts=record.attempts + 1,
            max_attempts=record.max_attempts,
            sent_at=record.sent_at,
            expires_at=record.expires_at,
        )
        return self._store[key].attempts

    async def delete(self, pre_auth_id: str, channel: str) -> None:
        """Удаляет запись из памяти.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).
        """
        key = self._key(pre_auth_id, channel)
        self._store.pop(key, None)
        self._expiry.pop(key, None)

    async def close(self) -> None:
        """No-op: в памяти закрывать нечего."""
