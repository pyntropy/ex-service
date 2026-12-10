"""HTTP-роутер модуля authz: единственное место маппинга Err → HTTP (правило 5).

POST /api/v1/authz/login — вход по логину/паролю: резолвит контракт в
ModuleRegistry (зарегистрирован в composition root main.py, D-4), доменные
ошибки мапит в статус-коды и тело {"error": {"code", "message"}}.
"""

from app.core.registry import module_registry
from app.modules.authz.errors import AuthzError, InvalidCredentials, ProviderUnavailable
from app.modules.authz.public_api import AuthzPublicApiProtocol
from app.modules.authz.schemas import LoginRequest, LoginResponse
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api/v1/authz", tags=["authz"])


@router.post("/login", response_model=LoginResponse, summary="Вход по логину и паролю")
async def login(request: LoginRequest) -> LoginResponse | JSONResponse:
    """Выполняет вход: проверяет учётные данные в IdP и выдаёт токены.

    Args:
        request: логин и пароль (FastAPI валидирует тело до входа в сценарий;
            пустые поля → 422 автоматически).

    Returns:
        LoginResponse при успехе либо ответ ошибки: 401 invalid_credentials,
        503 provider_unavailable (тело {"error": {"code", "message"}}).
    """
    api = module_registry.resolve(AuthzPublicApiProtocol)
    result = await api.login(request)
    if result.is_err:
        return _map_login_error(result.error)
    return result.value


def _map_login_error(error: AuthzError) -> JSONResponse:
    """Маппинг доменной ошибки входа в HTTP-ответ (единственное такое место).

    Args:
        error: доменная ошибка из публичного API модуля.

    Returns:
        JSONResponse: 401 для InvalidCredentials, 503 для ProviderUnavailable,
        500 для прочих доменных ошибок; детали внутренностей не раскрываются.
    """
    if isinstance(error, InvalidCredentials):
        status_code = status.HTTP_401_UNAUTHORIZED
    elif isinstance(error, ProviderUnavailable):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": error.code, "message": error.message}},
    )
