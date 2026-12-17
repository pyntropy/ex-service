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
