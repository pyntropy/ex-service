"""Use Case: проверка OTP-кода (1 файл = 1 действие).

Сценарий: argon2id verify введённого кода; при провале attempts++
(HINCRBY); при исчерпании лимита (5) — MaxAttemptsExceeded; при успехе
запись удаляется из хранилища (код больше не нужен).
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.otp.code import verify_code
from app.modules.otp.errors import (
    InvalidOtpCode,
    MaxAttemptsExceeded,
    OtpError,
    OtpExpired,
    ProviderUnavailable,
)
from app.modules.otp.ports import OtpPort
from app.modules.otp.schemas import VerifyOtpInput

logger = structlog.get_logger()


class VerifyOtpUseCase:
    """Сценарий проверки OTP: хеш из Valkey → argon2id verify → попытки."""

    def __init__(self, port: OtpPort) -> None:
        """Сохраняет зависимость от хранилища (инжект через конструктор, D-4).

        Args:
            port: хранилище OTP-записей (Valkey или mock).
        """
        self._port = port

    async def execute(self, input: VerifyOtpInput) -> Result[None, OtpError]:
        """Проверяет код: успех — удаляет запись; провал — attempts++.

        Args:
            input: pre_auth_id, канал, введённый код.

        Returns:
            Ok(None) при успехе; Err(InvalidOtpCode) при неверном коде;
            Err(MaxAttemptsExceeded) при исчерпании лимита; Err(OtpExpired)
            при истёкшем коде; Err(ProviderUnavailable) если хранилище
            недоступно.
        """
        try:
            record = await self._port.load(input.pre_auth_id, input.channel)
        except ProviderUnavailable:
            logger.warning("otp_load_failed", pre_auth_id=input.pre_auth_id)
            return Err(ProviderUnavailable())

        if record is None:
            return Err(OtpExpired())

        if record.attempts >= record.max_attempts:
            return Err(MaxAttemptsExceeded())

        if verify_code(record.code_hash, input.code):
            try:
                await self._port.delete(input.pre_auth_id, input.channel)
            except ProviderUnavailable:
                # Не критично: запись всё равно истечёт по TTL.
                logger.warning("otp_delete_failed", pre_auth_id=input.pre_auth_id)
            logger.info(
                "otp_verified",
                pre_auth_id=input.pre_auth_id,
                channel=input.channel,
            )
            return Ok(None)

        # Провал: attempts++ (лимит проверен выше).
        try:
            await self._port.increment_attempts(input.pre_auth_id, input.channel)
        except ProviderUnavailable:
            # Не критично: attempts не увеличен, но код всё равно неверный.
            logger.warning("otp_increment_attempts_failed", pre_auth_id=input.pre_auth_id)

        logger.warning(
            "otp_invalid_code",
            pre_auth_id=input.pre_auth_id,
            channel=input.channel,
            attempts=record.attempts + 1,
        )
        return Err(InvalidOtpCode())
