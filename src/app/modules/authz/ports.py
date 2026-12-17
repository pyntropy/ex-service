"""Порты модуля authz: контракт внешнего IdP (приватно — импорт извне запрещён).

Модуль не знает об адаптерах (правила 1 и 7 архитектуры): зависимость
инжектится в Use Case через конструктор; реализация — infrastructure/keycloak/.
"""

from dataclasses import dataclass
from typing import Protocol

from app.core.result import Result
from app.modules.authz.errors import AuthzError


@dataclass(frozen=True)
class KeycloakTokens:
    """Токены, выданные IdP при успешной проверке учёток."""

    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str | None
    sid: str | None = None
    """claim `sid` из access_token (IdP-сессия Keycloak); None если claim отсутствует.

    Используется внутренними потребителями (registration) для связи auth_sessions
    с IdP-сессией; клиенту (authz/login) sid не возвращается.
    """


class KeycloakPort(Protocol):
    """Контракт проверки учёток во внешнем IdP (Keycloak)."""

    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]:
        """Проверяет логин/пароль в IdP (password grant).

        Args:
            login: логин пользователя.
            password: пароль пользователя.

        Returns:
            Ok(KeycloakTokens) при успехе либо Err с доменной ошибкой:
            InvalidCredentials (учётные данные отклонены) или
            ProviderUnavailable (IdP недоступен). Порт не бросает исключений
            для ожидаемых ошибок (правило 5).
        """
        ...
