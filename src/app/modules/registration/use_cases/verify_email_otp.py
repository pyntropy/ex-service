"""Use Case: подтверждение email-OTP для регистрации (1 файл = 1 действие).

Сценарий: извлечение pre_auth из cookie → проверка состояния → rate-limit →
проверка OTP → обновление pre_auth (step=email_verified).
"""

import structlog
from app.core.result import Err, Ok, Result
from app.modules.otp.public_api import OtpPublicApiProtocol
from app.modules.otp.schemas import VerifyOtpInput
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol
from app.modules.pre_auth.schemas import StepInput
from app.modules.rate_limit.public_api import RateLimitPublicApiProtocol
from app.modules.rate_limit.schemas import CheckLimitInput
from app.modules.registration.errors import (
    FlowExpired,
    InvalidOtp,
    InvalidStep,
    OtpAttemptsExceeded,
    OtpExpired,
    ProviderUnavailableError,
    RateLimitError,
    RegistrationError,
)
from app.modules.registration.schemas import OtpCodeRequest, RegistrationEmailVerifyResponse

logger = structlog.get_logger()


class VerifyEmailOtpUseCase:
    """Сценарий подтверждения email-OTP для регистрации."""

    def __init__(
        self,
        rate_limit: RateLimitPublicApiProtocol,
        pre_auth: PreAuthPublicApiProtocol,
        otp: OtpPublicApiProtocol,
    ) -> None:
        """Сохраняет зависимости (инжект через конструктор, D-4).

        Args:
            rate_limit: порт rate-limit (проверка лимитов перед обработкой).
            pre_auth: публичный API модуля pre_auth (чтение/обновление сессии).
            otp: публичный API модуля otp (проверка OTP-кода).
        """
        self._rate_limit = rate_limit
        self._pre_auth = pre_auth
        self._otp = otp

    async def execute(
        self, input: OtpCodeRequest, pre_auth_id: str, ip: str
    ) -> Result[RegistrationEmailVerifyResponse, RegistrationError]:
        """Выполняет сценарий подтверждения email-OTP.

        Args:
            input: OTP-код (валидация уже сделана Pydantic в router).
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).
            ip: IP-адрес клиента (для rate-limit).

        Returns:
            Ok(RegistrationEmailVerifyResponse) при успехе (step='phone');
            Err с доменной ошибкой при неверном коде, истёкшей сессии и т.п.
        """
        # 1. Извлечение pre_auth из cookie (передан Router'ом).
        session_result = await self._pre_auth.get_session(pre_auth_id)
        if session_result.is_err:
            logger.warning("pre_auth_get_failed", pre_auth_id=pre_auth_id)
            return Err(FlowExpired())

        session = session_result.value

        # 2. Проверка состояния pre_auth.
        if session.status != "active":
            logger.warning("pre_auth_not_active", pre_auth_id=pre_auth_id, status=session.status)
            return Err(FlowExpired())

        if session.step != "email":
            logger.warning("pre_auth_invalid_step", pre_auth_id=pre_auth_id, step=session.step)
            return Err(InvalidStep())

        # 3. Rate-limit попыток проверки кода (≤ 10 verify/час на IP).
        rate_result = await self._rate_limit.check_limit(
            CheckLimitInput(operation="ip:otp_verify", identifier=ip)
        )
        if rate_result.is_err:
            logger.warning("registration_otp_verify_rate_limited", ip=ip)
            return Err(RateLimitError())

        # 4. Проверка OTP-кода.
        otp_result = await self._otp.verify_otp(
            VerifyOtpInput(pre_auth_id=pre_auth_id, channel="email", code=input.code)
        )
        if otp_result.is_err:
            error = otp_result.error
            # Маппинг ошибок OTP-порта в доменные ошибки registration.
            if error.code == "invalid_otp_code":
                logger.info("registration_otp_failed", pre_auth_id=pre_auth_id)
                return Err(InvalidOtp())
            elif error.code == "max_attempts_exceeded":
                logger.warning("registration_otp_attempts_exceeded", pre_auth_id=pre_auth_id)
                return Err(OtpAttemptsExceeded())
            elif error.code == "otp_expired":
                logger.info("registration_otp_expired", pre_auth_id=pre_auth_id)
                return Err(OtpExpired())
            elif error.code == "otp_provider_unavailable":
                logger.warning("registration_otp_provider_unavailable", pre_auth_id=pre_auth_id)
                return Err(ProviderUnavailableError())
            else:
                # Неизвестная ошибка OTP-порта — fail-closed.
                logger.error(
                    "registration_otp_unknown_error",
                    pre_auth_id=pre_auth_id,
                    code=error.code,
                )
                return Err(ProviderUnavailableError())

        # 5. Обновление pre_auth (step=email_verified).
        step_result = await self._pre_auth.step_session(
            StepInput(pre_auth_id=pre_auth_id, step="email_verified")
        )
        if step_result.is_err:
            logger.warning("pre_auth_step_failed", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        logger.info("registration_email_verified", pre_auth_id=pre_auth_id)
        return Ok(RegistrationEmailVerifyResponse(step="phone"))
