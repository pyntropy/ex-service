"""Mock-адаптер SMS: лог в Loki, без реальной отправки (Q16, D-4).

Реализует SmsPort: «отправляет» код (логирует), не делает реальной отправки.
Боевой провайдер — отдельный change при деплое.
"""

import structlog

logger = structlog.get_logger()


class MockSmsAdapter:
    """Реализация SmsPort без сети: логирование «отправки» в Loki."""

    def __init__(self) -> None:
        """Инициализирует адаптер (журнал отправленных — для тестов)."""
        self.sent: list[tuple[str, str]] = []
        """Журнал отправленных SMS (телефон, код) для тестов."""

    async def send(self, phone: str, code: str) -> None:
        """«Отправляет» OTP-код на телефон: логирует, не отправляет реально.

        Args:
            phone: телефон получателя (E.164).
            code: 6-значный код.

        Raises:
            ProviderUnavailable: никогда (mock всегда успешен).
        """
        self.sent.append((phone, code))
        logger.info(
            "sms_mock_sent",
            phone=phone,
            code=code,  # В логах — открытый код для отладки (только mock!).
        )
