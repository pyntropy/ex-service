"""Unit-тесты LoginUseCase: FakeKeycloakPort, без БД и без HTTP (правило 13)."""

import asyncio

import structlog
from app.core.result import Err, Ok, Result
from app.modules.authz.errors import AuthzError, InvalidCredentials, ProviderUnavailable
from app.modules.authz.ports import KeycloakTokens
from app.modules.authz.schemas import LoginRequest, LoginResponse
from app.modules.authz.use_cases.login import LoginUseCase

TOKENS = KeycloakTokens(
    access_token="access-jwt",
    token_type="Bearer",
    expires_in=300,
    refresh_token="refresh-jwt",
)


class FakeKeycloakPort:
    """Fake-порт: возвращает заданный результат authenticate() и пишет вызовы."""

    def __init__(self, result: Result[KeycloakTokens, AuthzError]) -> None:
        """Сохраняет результат, который будет возвращён из authenticate()."""
        self._result = result
        self.calls: list[tuple[str, str]] = []

    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]:
        """Записывает вызов и возвращает заданный результат."""
        self.calls.append((login, password))
        return self._result


def test_login_success() -> None:
    """Успех: Ok(LoginResponse) с токенами IdP; порт вызван с логином/паролем."""
    port = FakeKeycloakPort(Ok(TOKENS))
    use_case = LoginUseCase(port)
    result = asyncio.run(use_case.execute(LoginRequest(login="user", password="pass")))
    assert result.is_ok
    response = result.value
    assert isinstance(response, LoginResponse)
    assert response.access_token == "access-jwt"
    assert response.token_type == "Bearer"
    assert response.expires_in == 300
    assert response.refresh_token == "refresh-jwt"
    assert port.calls == [("user", "pass")]


def test_login_invalid_credentials() -> None:
    """IdP отклонил учётные данные: Err(InvalidCredentials) проброшен наружу."""
    port = FakeKeycloakPort(Err(InvalidCredentials()))
    use_case = LoginUseCase(port)
    result = asyncio.run(use_case.execute(LoginRequest(login="user", password="bad")))
    assert result.is_err
    assert isinstance(result.error, InvalidCredentials)
    assert result.error.code == "invalid_credentials"


def test_login_provider_unavailable() -> None:
    """IdP недоступен: Err(ProviderUnavailable) проброшен наружу."""
    port = FakeKeycloakPort(Err(ProviderUnavailable()))
    use_case = LoginUseCase(port)
    result = asyncio.run(use_case.execute(LoginRequest(login="user", password="pass")))
    assert result.is_err
    assert isinstance(result.error, ProviderUnavailable)
    assert result.error.code == "provider_unavailable"


def test_password_and_tokens_not_logged() -> None:
    """Пароль и токены не попадают в логи (spec authz/login, правило 12)."""
    port = FakeKeycloakPort(Ok(TOKENS))
    use_case = LoginUseCase(port)
    with structlog.testing.capture_logs() as logs:
        asyncio.run(use_case.execute(LoginRequest(login="user", password="s3cret-password")))
    rendered = str(logs)
    assert "s3cret-password" not in rendered
    assert "access-jwt" not in rendered
    assert "refresh-jwt" not in rendered
