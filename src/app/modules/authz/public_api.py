"""Публичный API модуля authz: единственная точка входа для других модулей (правило 2).

Контракт AuthzPublicApiProtocol регистрируется в ModuleRegistry через
create_authz_public_api() в composition root (main.py): модуль не может
импортировать infrastructure с адаптерами, поэтому регистрация с инжектом
порта выполняется вне модуля (D-4).
"""

from typing import Protocol, runtime_checkable

from app.core.result import Result
from app.modules.authz.errors import AuthzError
from app.modules.authz.ports import KeycloakPort
from app.modules.authz.schemas import LoginRequest, LoginResponse
from app.modules.authz.use_cases.login import LoginUseCase


@runtime_checkable
class AuthzPublicApiProtocol(Protocol):
    """Контракт публичного API модуля authz."""

    async def login(self, request: LoginRequest) -> Result[LoginResponse, AuthzError]:
        """Выполняет вход по логину/паролю.

        Args:
            request: логин и пароль.

        Returns:
            Ok(LoginResponse) с токенами IdP либо Err с доменной ошибкой.
        """
        ...


class AuthzPublicApi:
    """Реализация AuthzPublicApiProtocol: делегирует LoginUseCase."""

    def __init__(self, login_use_case: LoginUseCase) -> None:
        """Сохраняет Use Case сценария входа.

        Args:
            login_use_case: скомпонованный Use Case входа.
        """
        self._login_use_case = login_use_case

    async def login(self, request: LoginRequest) -> Result[LoginResponse, AuthzError]:
        """Выполняет вход (делегирование Use Case).

        Args:
            request: логин и пароль.

        Returns:
            Ok(LoginResponse) либо Err с доменной ошибкой.
        """
        return await self._login_use_case.execute(request)


def create_authz_public_api(keycloak: KeycloakPort) -> AuthzPublicApi:
    """Фабрика для composition root: собирает Use Case с инжектом порта.

    Args:
        keycloak: адаптер IdP (KeycloakAdapter или MockKeycloakAdapter).

    Returns:
        AuthzPublicApi: готовый к регистрации в ModuleRegistry экземпляр.
    """
    return AuthzPublicApi(LoginUseCase(keycloak))
