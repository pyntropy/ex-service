"""Use Case: отправка OTP-кода (1 файл = 1 действие).

Сценарий: генерация 6-значного кода, argon2id-хеш, запись в хранилище
(TTL 5 мин жёсткий), отправка через SMS-порт (phone-канал) или
email-порт (email-канал; mock — лог в Loki, smtp — боевая отправка).
"""

from datetime import UTC, datetime, timedelta

import structlog
from app.core.result import Err, Ok, Result
from app.modules.otp.code import generate_code, hash_code
from app.modules.otp.errors import OtpError, ProviderUnavailable
from app.modules.otp.ports import EmailPort, OtpPort, SmsPort
from app.modules.otp.schemas import OtpRecord, SendOtpInput

logger = structlog.get_logger()

OTP_TTL_SECONDS = 300  # 5 минут (жёсткий, не sliding)
MAX_ATTEMPTS = 5
"""Лимит попыток проверки кода (после исчерпания требуется resend)."""


class SendOtpUseCase:
    """Сценарий отправки OTP: код → хеш → хранилище → SMS/email."""

    def __init__(self, port: OtpPort, sms: SmsPort, email: EmailPort) -> None:
        """Сохраняет зависимости (инжект через конструктор, D-4).

        Args:
            port: хранилище OTP-записей (Valkey или mock).
            sms: SMS-шлюз (mock или боевой провайдер).
            email: email-шлюз (MockEmailAdapter или SmtpEmailAdapter).
        """
        self._port = port
        self._sms = sms
        self._email = email

    async def execute(self, input: SendOtpInput) -> Result[None, OtpError]:
        """Генерирует код, сохраняет запись, отправляет по каналу.

        Args:
            input: pre_auth_id, канал (email/phone), назначение (email/телефон).

        Returns:
            Ok(None) при успехе; Err(ProviderUnavailable) если хранилище или
            шлюз (SMS/email) недоступны. Открытый код НЕ возвращается наружу.
        """
        code = generate_code()
        now = datetime.now(UTC)
        record = OtpRecord(
            code_hash=hash_code(code),
            attempts=0,
            max_attempts=MAX_ATTEMPTS,
            sent_at=now,
            expires_at=now + timedelta(seconds=OTP_TTL_SECONDS),
        )

        try:
            await self._port.save(record, input.pre_auth_id, input.channel, OTP_TTL_SECONDS)
        except ProviderUnavailable:
            logger.warning("otp_save_failed", pre_auth_id=input.pre_auth_id)
            return Err(ProviderUnavailable())

        # Отправка по каналу: phone — SMS, email — email-порт.
        if input.channel == "phone":
            try:
                await self._sms.send(input.destination, code)
            except ProviderUnavailable:
                # SMS-шлюз недоступен: код уже сохранён, но не доставлен.
                # Возвращаем Err — пользователь запросит resend.
                logger.warning("otp_sms_failed", pre_auth_id=input.pre_auth_id)
                return Err(ProviderUnavailable())
        elif input.channel == "email":
            try:
                await self._email.send(input.destination, code)
            except ProviderUnavailable:
                # Email-шлюз недоступен: код уже сохранён, но не доставлен.
                logger.warning("otp_email_failed", pre_auth_id=input.pre_auth_id)
                return Err(ProviderUnavailable())

        logger.info(
            "otp_sent",
            pre_auth_id=input.pre_auth_id,
            channel=input.channel,
        )
        return Ok(None)
