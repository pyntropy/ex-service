"""Unit-тесты AuthzPublicApi: делегирование Use Case и соответствие протоколу (правило 6)."""

import asyncio

from app.core.registry import ModuleRegistry
from app.core.result import Ok, Result
from app.modules.authz.errors import AuthzError
from app.modules.authz.ports import KeycloakTokens
from app.modules.authz.public_api import (
    AuthzPublicApi,
    AuthzPublicApiProtocol,
    create_authz_public_api,
)
from app.modules.authz.schemas import LoginRequest

TOKENS = KeycloakTokens(
    access_token="access-jwt",
    token_type="Bearer",
    expires_in=300,
    refresh_token=None,
)


class FakeKeycloakPort:
    """Fake-порт: возвращает заданный результат authenticate()."""

    def __init__(self, result: Result[KeycloakTokens, AuthzError]) -> None:
        self._result = result

    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]:
        return self._result


def test_factory_result_is_protocol_conformant() -> None:
    """create_authz_public_api() возвращает экземпляр, соответствующий протоколу."""
    api = create_authz_public_api(FakeKeycloakPort(Ok(TOKENS)))
    assert isinstance(api, AuthzPublicApi)
    assert isinstance(api, AuthzPublicApiProtocol)


def test_login_delegates_to_use_case() -> None:
    """login() через фабрику отдаёт токен порта как LoginResponse (делегирование)."""
    api = create_authz_public_api(FakeKeycloakPort(Ok(TOKENS)))
    result = asyncio.run(api.login(LoginRequest(login="user", password="pass")))
    assert result.is_ok
    assert result.value.access_token == "access-jwt"
    assert result.value.refresh_token is None


def test_registry_round_trip() -> None:
    """Контракт регистрируется в ModuleRegistry и резолвится обратно (D-4)."""
    registry = ModuleRegistry()
    api = create_authz_public_api(FakeKeycloakPort(Ok(TOKENS)))
    registry.register_contract(AuthzPublicApiProtocol, api)
    resolved = registry.resolve(AuthzPublicApiProtocol)
    assert resolved is api
