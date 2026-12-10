"""Mock-адаптер Keycloak: фиксированный профиль учёток для тестов (D-3).

Реализует KeycloakPort без сети: валиден только фиксированный профиль,
остальное — Err(InvalidCredentials). Выбирается по AUTH_PROVIDER=mock.
"""

from app.core.result import Err, Ok, Result
from app.modules.authz.errors import AuthzError, InvalidCredentials
from app.modules.authz.ports import KeycloakTokens

MOCK_LOGIN = "testuser"
MOCK_PASSWORD = "testpassword"

MOCK_TOKENS = KeycloakTokens(
    access_token="mock-access-token",
    token_type="Bearer",
    expires_in=300,
    refresh_token="mock-refresh-token",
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
        """Сверяет учётные данные с фиксированным профилем.

        Args:
            login: логин пользователя.
            password: пароль пользователя.

        Returns:
            Ok(MOCK_TOKENS) для валидного профиля, иначе Err(InvalidCredentials).
        """
        if login == self._login and password == self._password:
            return Ok(MOCK_TOKENS)
        return Err(InvalidCredentials())
