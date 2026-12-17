"""Mock-адаптер Keycloak: фиксированный профиль учёток для тестов (D-3).

Реализует KeycloakPort без сети: валиден только фиксированный профиль,
остальное — Err(InvalidCredentials). Выбирается по AUTH_PROVIDER=mock.
"""

from app.core.result import Ok, Result
from app.modules.authz.errors import AuthzError
from app.modules.authz.ports import KeycloakTokens

MOCK_LOGIN = "testuser"
MOCK_PASSWORD = "testpassword"

MOCK_TOKENS = KeycloakTokens(
    access_token="mock-access-token",
    token_type="Bearer",
    expires_in=300,
    refresh_token="mock-refresh-token",
    sid="11111111-1111-1111-1111-111111111111",
)


class MockKeycloakAdapter:
    """Реализация KeycloakPort без сети: фиксированный валидный профиль."""

    def __init__(self, login: str = MOCK_LOGIN, password: str = MOCK_PASSWORD) -> None:
        """Сохраняет валидный профиль учёток.

        Args:
            login: валидный логин (по умолчанию MOCK_LOGIN).
            password: валидный пароль (по умолчанию MOCK_PASSWORD).
        """
        self._login = login
        self._password = password

    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]:
        """Принимает любые учётные данные — заглушка для тестов регистрации.

        Для registration/profile password grant вызывается сразу после создания
        пользователя, поэтому mock принимает любую пару логин/пароль
        (в отличие от authz, где проверяется фиксированный профиль).

        Args:
            login: логин пользователя (игнорируется).
            password: пароль пользователя (игнорируется).

        Returns:
            Ok(MOCK_TOKENS) — всегда успешный вход (mock-режим).
        """
        return Ok(MOCK_TOKENS)
