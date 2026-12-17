"""HTTP-роутер модуля registration: единственное место маппинга Err → HTTP (правило 5).

POST /api/v1/registration/email — первый шаг регистрации: запрос email-OTP.
Устанавливает cookie reg_pre_auth (HttpOnly, Secure, SameSite=Strict,
Path=/api/v1/registration) для изоляции anonymous-сессий регистрации.
"""

import structlog
from app.core.registry import module_registry
from app.modules.registration.errors import (
    ProviderUnavailableError,
    RateLimitError,
    RegistrationError,
)
from app.modules.registration.public_api import RegistrationPublicApiProtocol
from app.modules.registration.schemas import EmailRequest, RegistrationEmailResponse
from fastapi import APIRouter, Request, Response, status
from fastapi.responses import JSONResponse

logger = structlog.get_logger()

router = APIRouter(prefix="/api/v1/registration", tags=["registration"])


@router.post(
    "/email",
    response_model=RegistrationEmailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Запрос email-OTP",
)
async def send_email_otp(
    request: Request,
    response: Response,
    email_request: EmailRequest,
) -> RegistrationEmailResponse | JSONResponse:
    """Выполняет первый шаг регистрации: проверяет email и отправляет OTP.

    Args:
        request: входящий запрос (IP, User-Agent для rate-limit и pre_auth).
        response: HTTP-ответ (для установки cookie reg_pre_auth).
        email_request: email пользователя (FastAPI валидирует тело до входа).

    Returns:
        RegistrationEmailResponse при успехе (step='email_otp_sent') + cookie;
        либо ответ ошибки: 429 rate_limited, 503 provider_unavailable.
    """
    # Резолв публичного API модуля registration из ModuleRegistry (D-4).
    api = module_registry.resolve(RegistrationPublicApiProtocol)

    # IP и User-Agent из запроса (для rate-limit и pre_auth).
    ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")

    result = await api.send_email_otp(email_request, ip, user_agent)
    if result.is_err:
        return _map_registration_error(result.error)

    # Успех: устанавливаем cookie reg_pre_auth.
    # TODO: pre_auth_id должен возвращаться из Use Case — сейчас его нет в ответе.
    # Пока cookie не устанавливаем (требует доработки Use Case).
    return result.value


def _map_registration_error(error: RegistrationError) -> JSONResponse:
    """Маппинг доменной ошибки регистрации в HTTP-ответ (единственное такое место).

    Args:
        error: доменная ошибка из публичного API модуля.

    Returns:
        JSONResponse: 429 для RateLimitError, 503 для ProviderUnavailableError,
        500 для прочих доменных ошибок; детали внутренностей не раскрываются.
    """
    if isinstance(error, RateLimitError):
        status_code = status.HTTP_429_TOO_MANY_REQUESTS
    elif isinstance(error, ProviderUnavailableError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": error.code, "message": error.message}},
    )
