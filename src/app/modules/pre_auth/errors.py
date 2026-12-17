"""Доменные ошибки модуля pre_auth (public surface — могут импортироваться извне).

Ожидаемые ошибки anonymous-сессий; возвращаются как Err(...), а не raise
(правило 5). В HTTP-слое маппятся в статус-коды через _map_error роутера
потребителя (registration/authz).
"""


class PreAuthError(Exception):
    """Базовая доменная ошибка модуля pre_auth."""

    code: str = "pre_auth_error"
    message: str = "Ошибка anonymous-сессии"


class PreAuthExpired(PreAuthError):
    """Сессия истекла (TTL 30 мин не обновлялся) или не найдена в Valkey."""

    code = "pre_auth_expired"
    message = "Сессия истекла, начните заново"


class InvalidStep(PreAuthError):
    """Переход шага state-машины недопустим из текущего состояния."""

    code = "invalid_step"
    message = "Недопустимый шаг сессии"


class InvalidSessionType(PreAuthError):
    """Неизвестный тип сессии (не registration/login) — программная ошибка вызывающего."""

    code = "invalid_session_type"
    message = "Неизвестный тип сессии"


class EncryptionError(PreAuthError):
    """Ошибка шифрования/расшифровки ПДн (неверный ключ Fernet)."""

    code = "pre_auth_encryption_error"
    message = "Ошибка шифрования сессии"


class ProviderUnavailable(PreAuthError):
    """Хранилище (Valkey) недоступно: сессия не может быть прочитана/записана."""

    code = "pre_auth_provider_unavailable"
    message = "Хранилище сессий временно недоступно"
