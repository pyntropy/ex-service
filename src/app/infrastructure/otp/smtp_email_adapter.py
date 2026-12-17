"""Боевой email-адаптер: отправка OTP-кодов через SMTP (aiosmtplib).

Реализует EmailPort: выбор провайдера — EMAIL_PROVIDER=smtp. Ошибки SMTP
превращаются в ProviderUnavailable (Use Case вернёт Err).
"""

from email.message import EmailMessage

import aiosmtplib
import structlog
from app.core.config import Settings
from app.modules.otp.errors import ProviderUnavailable

logger = structlog.get_logger()

DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_SMTP_PORT = 587
"""Дефолтный порт SMTP (STARTTLS)."""


class SmtpEmailAdapter:
    """Реализация EmailPort через SMTP (aiosmtplib)."""

    def __init__(self, settings: Settings) -> None:
        """Сохраняет настройки SMTP из Settings.

        Args:
            settings: настройки приложения (smtp_host, smtp_port, smtp_user,
                smtp_password, smtp_from, smtp_use_tls, smtp_starttls).
        """
        self._host = settings.smtp_host or ""
        self._port = settings.smtp_port
        self._username = settings.smtp_user
        self._password = (
            settings.smtp_password.get_secret_value() if settings.smtp_password else None
        )
        self._sender = settings.smtp_from
        self._use_tls = settings.smtp_use_tls
        self._starttls = settings.smtp_starttls

    async def send(self, email: str, code: str) -> None:
        """Отправляет OTP-код на email через SMTP.

        Args:
            email: адрес получателя.
            code: 6-значный код.

        Raises:
            ProviderUnavailable: SMTP-сервер недоступен или отправка не удалась.
        """
        message = EmailMessage()
        message["From"] = self._sender or self._username or "ex-bank@localhost"
        message["To"] = email
        message["Subject"] = "Код подтверждения Ex-bank"
        message.set_content(f"Ваш код подтверждения: {code}")

        try:
            await aiosmtplib.send(
                message,
                hostname=self._host,
                port=self._port,
                username=self._username,
                password=self._password,
                use_tls=self._use_tls,
                start_tls=self._starttls,
                timeout=DEFAULT_TIMEOUT_SECONDS,
            )
        except aiosmtplib.SMTPException as exc:
            # Все сетевые/SMTP-ошибки — ProviderUnavailable (Use Case вернёт Err).
            logger.warning(
                "email_smtp_failed",
                host=self._host,
                port=self._port,
                reason=str(exc),
            )
            raise ProviderUnavailable from exc

        logger.info("email_smtp_sent", host=self._host, port=self._port)
