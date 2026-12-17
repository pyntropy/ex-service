"""HTTP-роутер модуля registration: единственное место маппинга Err → HTTP (правило 5).

POST /api/v1/registration/email — первый шаг регистрации: запрос email-OTP.
POST /api/v1/registration/email/verify — второй шаг: подтверждение email-OTP.
POST /api/v1/registration/phone — третий шаг: запрос SMS-OTP на телефон.
POST /api/v1/registration/phone/verify — четвёртый шаг: подтверждение SMS-OTP.
POST /api/v1/registration/profile — пятый шаг: профиль и пароль (завершение).
Устанавливает cookie reg_pre_auth (HttpOnly, Secure, SameSite=Strict,
Path=/api/v1/registration) для изоляции anonymous-сессий регистрации.
"""

import structlog
from app.core.registry import module_registry
from app.modules.registration.errors import (
    FlowExpired,
    InternalError,
    InvalidOtp,
    InvalidStep,
    OtpAttemptsExceeded,
    OtpExpired,
    ProviderUnavailableError,
    RateLimitError,
    RegistrationError,
    WeakPasswordError,
)
from app.modules.registration.public_api import RegistrationPublicApiProtocol
from app.modules.registration.schemas import (
    EmailRequest,
    OtpCodeRequest,
    PhoneRequest,
    ProfileRequest,
    RegistrationEmailResponse,
    RegistrationEmailVerifyResponse,
    RegistrationPhoneResponse,
    RegistrationPhoneVerifyResponse,
    RegistrationProfileResponse,
)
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

    # Успех: устанавливаем cookie reg_pre_auth (если сессия создана).
    # При занятом email pre_auth_id=None — cookie не ставится (user enumeration).
    if result.value.pre_auth_id is not None:
        response.set_cookie(
            key="reg_pre_auth",
            value=result.value.pre_auth_id,
            httponly=True,
            secure=True,
            samesite="strict",
            path="/api/v1/registration",
        )

    return result.value


@router.post(
    "/email/verify",
    response_model=RegistrationEmailVerifyResponse,
    summary="Подтверждение email-OTP",
)
async def verify_email_otp(
    request: Request,
    otp_request: OtpCodeRequest,
) -> RegistrationEmailVerifyResponse | JSONResponse:
    """Выполняет второй шаг регистрации: подтверждение email-OTP.

    Args:
        request: входящий запрос (IP для rate-limit, cookie reg_pre_auth).
        otp_request: OTP-код (FastAPI валидирует тело до входа).

    Returns:
        RegistrationEmailVerifyResponse при успехе (step='phone');
        либо ответ ошибки: 401 invalid_otp, 403 flow_expired, 409 invalid_step,
        410 otp_expired, 429 rate_limited/otp_attempts_exceeded, 503 provider_unavailable.
    """
    # Извлечение pre_auth_id из cookie reg_pre_auth.
    pre_auth_id = request.cookies.get("reg_pre_auth")
    if not pre_auth_id:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"error": {"code": "flow_expired", "message": "Сессия регистрации истекла"}},
        )

    # Резолв публичного API модуля registration из ModuleRegistry (D-4).
    api = module_registry.resolve(RegistrationPublicApiProtocol)

    # IP из запроса (для rate-limit).
    ip = request.client.host if request.client else "unknown"

    result = await api.verify_email_otp(otp_request, pre_auth_id, ip)
    if result.is_err:
        return _map_verify_error(result.error)

    return result.value


@router.post(
    "/phone",
    response_model=RegistrationPhoneResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Запрос SMS-OTP на телефон",
)
async def send_phone_otp(
    request: Request,
    phone_request: PhoneRequest,
) -> RegistrationPhoneResponse | JSONResponse:
    """Выполняет третий шаг регистрации: проверяет телефон и отправляет SMS-OTP.

    Args:
        request: входящий запрос (IP для rate-limit, cookie reg_pre_auth).
        phone_request: телефон пользователя (FastAPI валидирует тело до входа).

    Returns:
        RegistrationPhoneResponse при успехе (step='phone_otp_sent');
        либо ответ ошибки: 403 flow_expired, 409 invalid_step, 429 rate_limited,
        503 provider_unavailable.
    """
    # Извлечение pre_auth_id из cookie reg_pre_auth.
    pre_auth_id = request.cookies.get("reg_pre_auth")
    if not pre_auth_id:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"error": {"code": "flow_expired", "message": "Сессия регистрации истекла"}},
        )

    # Резолв публичного API модуля registration из ModuleRegistry (D-4).
    api = module_registry.resolve(RegistrationPublicApiProtocol)

    result = await api.send_phone_otp(phone_request, pre_auth_id)
    if result.is_err:
        return _map_phone_error(result.error)

    return result.value


@router.post(
    "/phone/verify",
    response_model=RegistrationPhoneVerifyResponse,
    summary="Подтверждение SMS-OTP",
)
async def verify_phone_otp(
    request: Request,
    otp_request: OtpCodeRequest,
) -> RegistrationPhoneVerifyResponse | JSONResponse:
    """Выполняет четвёртый шаг регистрации: подтверждение SMS-OTP.

    Args:
        request: входящий запрос (IP для rate-limit, cookie reg_pre_auth).
        otp_request: OTP-код (FastAPI валидирует тело до входа).

    Returns:
        RegistrationPhoneVerifyResponse при успехе (step='profile');
        либо ответ ошибки: 401 invalid_otp, 403 flow_expired, 409 invalid_step,
        410 otp_expired, 429 rate_limited/otp_attempts_exceeded, 503 provider_unavailable.
    """
    # Извлечение pre_auth_id из cookie reg_pre_auth.
    pre_auth_id = request.cookies.get("reg_pre_auth")
    if not pre_auth_id:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"error": {"code": "flow_expired", "message": "Сессия регистрации истекла"}},
        )

    # Резолв публичного API модуля registration из ModuleRegistry (D-4).
    api = module_registry.resolve(RegistrationPublicApiProtocol)

    # IP из запроса (для rate-limit).
    ip = request.client.host if request.client else "unknown"

    result = await api.verify_phone_otp(otp_request, pre_auth_id, ip)
    if result.is_err:
        return _map_verify_error(result.error)

    return result.value


@router.post(
    "/profile",
    response_model=RegistrationProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Завершение регистрации: профиль и пароль",
)
async def complete_registration(
    request: Request,
    response: Response,
    profile_request: ProfileRequest,
) -> RegistrationProfileResponse | JSONResponse:
    """Выполняет пятый шаг регистрации: создание пользователя и выдача токенов.

    Args:
        request: входящий запрос (IP, User-Agent для device_info, cookie reg_pre_auth).
        response: HTTP-ответ (устанавливает cookie refresh_token).
        profile_request: ФИО и пароль (FastAPI валидирует тело до входа).

    Returns:
        RegistrationProfileResponse при успехе (профиль + access_token);
        cookie refresh_token (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/authz);
        либо ответ ошибки: 400 weak_password, 403 flow_expired, 409 invalid_step,
        503 provider_unavailable, 500 internal_error.
    """
    # Извлечение pre_auth_id из cookie reg_pre_auth.
    pre_auth_id = request.cookies.get("reg_pre_auth")
    if not pre_auth_id:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"error": {"code": "flow_expired", "message": "Сессия регистрации истекла"}},
        )

    # Резолв публичного API модуля registration из ModuleRegistry (D-4).
    api = module_registry.resolve(RegistrationPublicApiProtocol)

    # Device info для auth_sessions и outbox.
    device_info = {
        "user_agent": request.headers.get("user-agent", "unknown"),
        "ip_address": request.client.host if request.client else "unknown",
    }

    result = await api.complete_registration(profile_request, pre_auth_id, device_info)
    if result.is_err:
        return _map_profile_error(result.error)

    outcome = result.value

    # Установка cookie refresh_token (HttpOnly, Secure, SameSite=Strict,
    # Path=/api/v1/authz — по спеке docs/API/registration/profile.md).
    if outcome.refresh_token:
        response.set_cookie(
            key="refresh_token",
            value=outcome.refresh_token,
            httponly=True,
            secure=True,
            samesite="strict",
            path="/api/v1/authz",
        )

    return outcome.response


def _map_profile_error(error: RegistrationError) -> JSONResponse:
    """Маппинг доменной ошибки завершения регистрации в HTTP-ответ.

    Args:
        error: доменная ошибка из публичного API модуля.

    Returns:
        JSONResponse: 400 для WeakPasswordError, 403 для FlowExpired,
        409 для InvalidStep, 503 для ProviderUnavailableError,
        500 для InternalError; детали внутренностей не раскрываются.
    """
    if isinstance(error, WeakPasswordError):
        status_code = status.HTTP_400_BAD_REQUEST
    elif isinstance(error, FlowExpired):
        status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(error, InvalidStep):
        status_code = status.HTTP_409_CONFLICT
    elif isinstance(error, ProviderUnavailableError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    elif isinstance(error, InternalError):
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": error.code, "message": error.message}},
    )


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


def _map_verify_error(error: RegistrationError) -> JSONResponse:
    """Маппинг доменной ошибки подтверждения OTP в HTTP-ответ.

    Args:
        error: доменная ошибка из публичного API модуля.

    Returns:
        JSONResponse: 401 для InvalidOtp, 403 для FlowExpired, 409 для InvalidStep,
        410 для OtpExpired, 429 для RateLimitError/OtpAttemptsExceeded,
        503 для ProviderUnavailableError; детали внутренностей не раскрываются.
    """
    if isinstance(error, InvalidOtp):
        status_code = status.HTTP_401_UNAUTHORIZED
    elif isinstance(error, FlowExpired):
        status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(error, InvalidStep):
        status_code = status.HTTP_409_CONFLICT
    elif isinstance(error, OtpExpired):
        status_code = status.HTTP_410_GONE
    elif isinstance(error, (RateLimitError, OtpAttemptsExceeded)):
        status_code = status.HTTP_429_TOO_MANY_REQUESTS
    elif isinstance(error, ProviderUnavailableError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": error.code, "message": error.message}},
    )


def _map_phone_error(error: RegistrationError) -> JSONResponse:
    """Маппинг доменной ошибки запроса SMS-OTP в HTTP-ответ.

    Args:
        error: доменная ошибка из публичного API модуля.

    Returns:
        JSONResponse: 403 для FlowExpired, 409 для InvalidStep,
        429 для RateLimitError, 503 для ProviderUnavailableError;
        детали внутренностей не раскрываются.
    """
    if isinstance(error, FlowExpired):
        status_code = status.HTTP_403_FORBIDDEN
    elif isinstance(error, InvalidStep):
        status_code = status.HTTP_409_CONFLICT
    elif isinstance(error, RateLimitError):
        status_code = status.HTTP_429_TOO_MANY_REQUESTS
    elif isinstance(error, ProviderUnavailableError):
        status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    else:
        status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": error.code, "message": error.message}},
    )
