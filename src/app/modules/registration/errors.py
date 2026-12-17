"""Доменные ошибки модуля registration (public surface — могут импортироваться извне).

Ожидаемые ошибки регистрации; возвращаются как Err(...), а не raise
(правило 5). В HTTP-слое маппятся в статус-коды через _map_error роутера.
"""


class RegistrationError(Exception):
    """Базовая доменная ошибка модуля registration."""

    code: str = "registration_error"
    message: str = "Ошибка регистрации"


class ValidationError(RegistrationError):
    """Некорректные данные в запросе (формат email, отсутствие поля)."""

    code = "validation_error"
    message = "Некорректные данные в запросе"


class RateLimitError(RegistrationError):
    """Превышен rate-limit (OTP-запросы на email или pre_auth на IP)."""

    code = "rate_limited"
    message = "Превышен лимит запросов"


class ProviderUnavailableError(RegistrationError):
    """Внешний сервис недоступен (Keycloak, Valkey) — fail-closed."""

    code = "provider_unavailable"
    message = "Сервис временно недоступен"


class FlowExpired(RegistrationError):
    """Pre_auth-сессия истекла или завершена (TTL 10 мин sliding)."""

    code = "flow_expired"
    message = "Сессия регистрации истекла"


class InvalidStep(RegistrationError):
    """Пользователь пытается выполнить действие на неверном шаге."""

    code = "invalid_step"
    message = "Недопустимый шаг регистрации"


class InvalidOtp(RegistrationError):
    """Неверный OTP-код."""

    code = "invalid_otp"
    message = "Неверный OTP-код"


class OtpExpired(RegistrationError):
    """OTP-код истёк (TTL 5 мин жёсткий)."""

    code = "otp_expired"
    message = "Срок действия OTP-кода истёк"


class OtpAttemptsExceeded(RegistrationError):
    """Исчерпан лимит попыток проверки OTP (5 попыток)."""

    code = "otp_attempts_exceeded"
    message = "Превышен лимит попыток OTP"


class WeakPasswordError(RegistrationError):
    """Слабый пароль или пароли не совпадают."""

    code = "weak_password"
    message = (
        "Пароль должен содержать минимум 12 символов, "
        "цифру, заглавную и строчную буквы, спецсимвол."
    )


class InternalError(RegistrationError):
    """Внутренняя ошибка (БД упала после создания пользователя в Keycloak)."""

    code = "internal_error"
    message = "Внутренняя ошибка сервиса. Попробуйте позже."
