"""State-машины anonymous-сессий pre_auth: допустимые переходы шагов.

Регистрация: email → email_verified → phone → phone_verified → completed.
Вход: otp_pending → completed.

Переходы валидируются в Use Case (правило 3: бизнес-логика в execute()),
repository только выполняет запросы.
"""

REGISTRATION_STEPS = ("email", "email_verified", "phone", "phone_verified", "completed")
"""Порядок шагов регистрации (последовательный)."""

LOGIN_STEPS = ("otp_pending", "completed")
"""Порядок шагов входа (последовательный)."""

REGISTRATION_TRANSITIONS: dict[str, str] = {
    "email": "email_verified",
    "email_verified": "phone",
    "phone": "phone_verified",
    "phone_verified": "completed",
}
"""Допустимые переходы регистрации: шаг → следующий шаг."""

LOGIN_TRANSITIONS: dict[str, str] = {
    "otp_pending": "completed",
}
"""Допустимые переходы входа: шаг → следующий шаг."""


def next_step(session_type: str, current: str) -> str | None:
    """Возвращает следующий шаг для данного состояния, либо None.

    Args:
        session_type: тип сессии (registration/login).
        current: текущий шаг.

    Returns:
        Следующий шаг или None, если переход недопустим/завершён.
    """
    transitions = REGISTRATION_TRANSITIONS if session_type == "registration" else LOGIN_TRANSITIONS
    return transitions.get(current)
