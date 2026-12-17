"""Доменные ошибки модуля otp (public surface — могут импортироваться извне).

Ожидаемые ошибки OTP-сценария; возвращаются как Err(...), а не raise
(правило 5). В HTTP-слое маппятся в статус-коды через _map_error роутера.
"""


class OtpError(Exception):
    """Базовая доменная ошибка модуля otp."""

    code: str = "otp_error"
    message: str = "Ошибка одноразового кода"


class InvalidOtpCode(OtpError):
    """Введён неверный код (argon2id verify вернул false)."""

    code = "invalid_otp_code"
    message = "Неверный код подтверждения"


class MaxAttemptsExceeded(OtpError):
    """Исчерпан лимит попыток (5) — требуется resend."""

    code = "max_attempts_exceeded"
    message = "Превышено количество попыток, запросите новый код"


class OtpExpired(OtpError):
    """Код истёк (TTL 5 мин) или не найден в Valkey."""

    code = "otp_expired"
    message = "Код подтверждения истёк, запросите новый"


class ProviderUnavailable(OtpError):
    """Хранилище (Valkey) или SMS-провайдер недоступен."""

    code = "otp_provider_unavailable"
    message = "Сервис подтверждения временно недоступен"
