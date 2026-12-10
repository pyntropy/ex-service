"""Use Case: вход по логину/паролю через внешний IdP (1 файл = 1 действие).

Read-only сценарий: записей в БД нет, поэтому без UoW и событий (D-7).
Пароль и токены не логируются (правило 12, spec authz/login).
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.authz.errors import AuthzError
from app.modules.authz.ports import KeycloakPort
from app.modules.authz.schemas import LoginRequest, LoginResponse

logger = structlog.get_logger()


class LoginUseCase:
    """Сценарий входа: проверка учёток в IdP и выдача токенов."""

    def __init__(self, keycloak: KeycloakPort) -> None:
        """Сохраняет зависимость от IdP (инжект через конструктор, D-4).

        Args:
            keycloak: порт проверки учёток во внешнем IdP.
        """
        self._keycloak = keycloak

    async def execute(self, request: LoginRequest) -> Result[LoginResponse, AuthzError]:
        """Выполняет вход по логину/паролю.

        Args:
            request: логин и пароль.

        Returns:
            Ok(LoginResponse) с токенами IdP либо Err с доменной ошибкой
            (InvalidCredentials / ProviderUnavailable). HTTP-слой не знает:
            маппинг Err в статус-коды делает router.py (правило 5).
        """
        result = await self._keycloak.authenticate(request.login, request.password)
        if result.is_err:
            logger.warning(
                "authz_login_failed",
                login=request.login,
                reason=result.error.code,
            )
            return Err(result.error)
        tokens = result.value
        logger.info("authz_login_succeeded", login=request.login)
        return Ok(
            LoginResponse(
                access_token=tokens.access_token,
                token_type=tokens.token_type,
                expires_in=tokens.expires_in,
                refresh_token=tokens.refresh_token,
            )
        )
