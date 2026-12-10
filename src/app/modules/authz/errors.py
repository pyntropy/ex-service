"""Доменные ошибки модуля authz (public surface — могут импортироваться извне).

Ожидаемые ошибки сценария входа; возвращаются как Err(...), а не raise
(правило 5). В HTTP-слое маппятся в статус-коды через _map_error роутера.
"""


class AuthzError(Exception):
    """Базовая доменная ошибка модуля authz."""

    code: str = "authz_error"
    message: str = "Ошибка авторизации"


class InvalidCredentials(AuthzError):
    """Логин/пароль отклонены внешним IdP (неверные учётные данные)."""

    code = "invalid_credentials"
    message = "Неверный логин или пароль"


class ProviderUnavailable(AuthzError):
    """Внешний IdP недоступен или не ответил в пределах таймаута."""

    code = "provider_unavailable"
    message = "Сервис аутентификации временно недоступен"
