"""Боевой адаптер Valkey для OTP-записей (D-2).

Реализует OtpPort: хранилище hash `otp:{pre_auth_id}:{channel}` — только
запись/чтение/инкремент/удаление. Генерация кода, argon2id-хеш, attempts,
TTL — в Use Cases (модуль). Выбирается в composition root (main.py).

Valkey-клиент — async (valkey.asyncio.Valkey), так как весь сервис async.
"""

from datetime import datetime

import structlog
import valkey.asyncio as valkey
from app.modules.otp.errors import ProviderUnavailable
from app.modules.otp.repository import OtpRepository
from app.modules.otp.schemas import OtpRecord
from valkey.exceptions import ValkeyError

logger = structlog.get_logger()


class ValkeyOtpAdapter:
    """Реализация OtpPort через Valkey: хранилище без бизнес-логики."""

    def __init__(self, client: valkey.Valkey, repository: OtpRepository | None = None) -> None:
        """Сохраняет клиент и репозиторий.

        Args:
            client: async-клиент Valkey (decode_responses=True).
            repository: репозиторий (по умолчанию создаётся из клиента).
        """
        self._client = client
        self._repository = repository or OtpRepository(client)

    @staticmethod
    def _key(pre_auth_id: str, channel: str) -> str:
        """Ключ Valkey для OTP-записи."""
        return f"otp:{pre_auth_id}:{channel}"

    @staticmethod
    def _to_record(data: dict[str, str]) -> OtpRecord:
        """Маппит hash из Valkey в OtpRecord.

        Args:
            data: поля hash (code_hash, attempts, max_attempts, sent_at,
                expires_at).

        Returns:
            OtpRecord.
        """
        return OtpRecord(
            code_hash=data["code_hash"],
            attempts=int(data["attempts"]),
            max_attempts=int(data["max_attempts"]),
            sent_at=datetime.fromisoformat(data["sent_at"]),
            expires_at=datetime.fromisoformat(data["expires_at"]),
        )

    async def save(
        self, record: OtpRecord, pre_auth_id: str, channel: str, ttl_seconds: int
    ) -> None:
        """Записывает hash в Valkey + TTL (жёсткий, не sliding).

        Args:
            record: OTP-запись.
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).
            ttl_seconds: TTL в секундах.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        key = self._key(pre_auth_id, channel)
        mapping = {
            "code_hash": record.code_hash,
            "attempts": str(record.attempts),
            "max_attempts": str(record.max_attempts),
            "sent_at": record.sent_at.isoformat(),
            "expires_at": record.expires_at.isoformat(),
        }
        try:
            await self._repository.hset(key, mapping)
            await self._repository.expire(key, ttl_seconds)
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="otp_save")
            raise ProviderUnavailable() from None

    async def load(self, pre_auth_id: str, channel: str) -> OtpRecord | None:
        """Читает OTP-запись из Valkey.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Returns:
            OtpRecord или None, если ключ отсутствует (TTL истёк).

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        try:
            data = await self._repository.hgetall(self._key(pre_auth_id, channel))
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="otp_load")
            raise ProviderUnavailable() from None

        if not data or "code_hash" not in data:
            return None
        return self._to_record(data)

    async def increment_attempts(self, pre_auth_id: str, channel: str) -> int:
        """Инкрементирует attempts (HINCRBY) при провале проверки.

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Returns:
            новое значение attempts.

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        try:
            return await self._repository.hincrby(self._key(pre_auth_id, channel), "attempts", 1)
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="otp_increment_attempts")
            raise ProviderUnavailable() from None

    async def delete(self, pre_auth_id: str, channel: str) -> None:
        """Удаляет OTP-запись (успешная проверка — код больше не нужен).

        Args:
            pre_auth_id: идентификатор сессии.
            channel: канал (email/phone).

        Raises:
            ProviderUnavailable: Valkey недоступен.
        """
        try:
            await self._repository.delete(self._key(pre_auth_id, channel))
        except ValkeyError:
            logger.warning("valkey_unavailable", operation="otp_delete")
            raise ProviderUnavailable() from None

    async def close(self) -> None:
        """Закрывает Valkey-клиент (вызывается composition root при остановке)."""
        await self._client.aclose()
