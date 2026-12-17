"""Mock-адаптер email: лог в Loki, без реальной отправки.

Реализует EmailPort: «отправляет» код (логирует email + код), не делает
реальной отправки. Выбор провайдера — EMAIL_PROVIDER=mock (дефолт).
Боевой SMTP-адаптер — SmtpEmailAdapter (EMAIL_PROVIDER=smtp).
"""

import structlog

logger = structlog.get_logger()


class MockEmailAdapter:
    """Реализация EmailPort без сети: логирование «отправки» в Loki."""

    def __init__(self) -> None:
        """Инициализирует адаптер (журнал отправленных — для тестов)."""
        self.sent: list[tuple[str, str]] = []
        """Журнал отправленных email (адрес, код) для тестов."""

    async def send(self, email: str, code: str) -> None:
        """«Отправляет» OTP-код на email: логирует, не отправляет реально.

        Args:
            email: адрес получателя.
            code: 6-значный код.

        Raises:
            ProviderUnavailable: никогда (mock всегда успешен).
        """
        self.sent.append((email, code))
        logger.info(
            "email_mock_sent",
            email=email,
            code=code,  # В логах — открытый код для отладки (только mock!).
        )
