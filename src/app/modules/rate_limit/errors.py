"""Доменные ошибки модуля rate_limit (public surface — могут импортироваться извне).

Ожидаемые ошибки rate-limit-сценария; возвращаются как Err(...), а не raise
(правило 5). В HTTP-слое маппятся в статус-коды через _map_error роутера.
"""


class RateLimitError(Exception):
    """Базовая доменная ошибка модуля rate_limit."""

    code: str = "rate_limit_error"
    message: str = "Ошибка ограничения скорости запросов"


class RateLimitExceeded(RateLimitError):
    """Превышен порог rate-limit (429)."""

    code = "rate_limited"
    message = "Превышено количество запросов, попробуйте позже"


class IpBlocked(RateLimitError):
    """IP заблокирован (429)."""

    code = "ip_blocked"
    message = "Доступ с вашего IP временно заблокирован"


class AccountLocked(RateLimitError):
    """Учётка заблокирована (429)."""

    code = "account_locked"
    message = "Учётка временно заблокирована, попробуйте позже"


class ProviderUnavailable(RateLimitError):
    """Хранилище (Valkey) недоступно (503, fail-closed)."""

    code = "rate_limit_provider_unavailable"
    message = "Сервис ограничения скорости временно недоступен"
