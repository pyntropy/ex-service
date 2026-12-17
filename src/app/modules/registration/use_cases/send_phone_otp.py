"""Use Case: запрос SMS-OTP на телефон для регистрации (1 файл = 1 действие).

Сценарий: извлечение pre_auth из cookie → проверка состояния → rate-limit →
проверка телефона в Keycloak → обновление pre_auth → отправка SMS-OTP.
User enumeration закрыт: занятый телефон → тот же ответ, что и свободный.
"""

import structlog
from app.core.hashing import hmac_identifier
from app.core.result import Err, Ok, Result
from app.modules.otp.public_api import OtpPublicApiProtocol
from app.modules.otp.schemas import SendOtpInput
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol
from app.modules.pre_auth.schemas import StepInput
from app.modules.rate_limit.public_api import RateLimitPublicApiProtocol
from app.modules.rate_limit.schemas import CheckLimitInput
from app.modules.registration.errors import (
    FlowExpired,
    InvalidStep,
    ProviderUnavailableError,
    RateLimitError,
    RegistrationError,
)
from app.modules.registration.ports import KeycloakAdminPort
from app.modules.registration.schemas import PhoneRequest, RegistrationPhoneResponse

logger = structlog.get_logger()


class SendPhoneOtpUseCase:
    """Сценарий запроса SMS-OTP на телефон для регистрации."""

    def __init__(
        self,
        rate_limit: RateLimitPublicApiProtocol,
        keycloak_admin: KeycloakAdminPort,
        pre_auth: PreAuthPublicApiProtocol,
        otp: OtpPublicApiProtocol,
        hmac_key: str | None = None,
    ) -> None:
        """Сохраняет зависимости (инжект через конструктор, D-4).

        Args:
            rate_limit: порт rate-limit (проверка лимитов перед обработкой).
            keycloak_admin: порт Keycloak Admin API (проверка занятости телефона).
            pre_auth: публичный API модуля pre_auth (чтение/обновление сессии).
            otp: публичный API модуля otp (отправка SMS-OTP).
            hmac_key: секретный ключ HMAC для идентификатора телефона
                (RATE_LIMIT_HMAC_KEY); None — fail-open (dev).
        """
        self._rate_limit = rate_limit
        self._keycloak_admin = keycloak_admin
        self._pre_auth = pre_auth
        self._otp = otp
        self._hmac_key = hmac_key

    async def execute(
        self, input: PhoneRequest, pre_auth_id: str
    ) -> Result[RegistrationPhoneResponse, RegistrationError]:
        """Выполняет сценарий запроса SMS-OTP на телефон.

        Args:
            input: телефон пользователя (валидация уже сделана Pydantic в router).
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).

        Returns:
            Ok(RegistrationPhoneResponse) при успехе (step='phone_otp_sent');
            Err с доменной ошибкой при истёкшей сессии, неверном шаге и т.п.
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

        if session.step != "email_verified":
            logger.warning("pre_auth_invalid_step", pre_auth_id=pre_auth_id, step=session.step)
            return Err(InvalidStep())

        # 3. Rate-limit SMS-запросов на телефон (≤ 3 SMS/час на телефон).
        # Идентификатор телефона — HMAC-SHA256 (RATE_LIMIT_HMAC_KEY); без ключа
        # (dev) — fail-open: открытый телефон (не ломает dev-режим).
        phone_hash = hmac_identifier(input.phone, self._hmac_key)
        rate_result = await self._rate_limit.check_limit(
            CheckLimitInput(operation="phone", identifier=phone_hash)
        )
        if rate_result.is_err:
            logger.warning("registration_phone_rate_limited", phone_hash=phone_hash)
            return Err(RateLimitError())

        # 4. Проверка занятости телефона в Keycloak.
        # User enumeration закрыт: занятый телефон → тот же ответ, что и свободный.
        try:
            user_id = await self._keycloak_admin.find_user_by_phone(input.phone)
        except Exception:
            logger.error("keycloak_admin_lookup_failed", phone=input.phone)
            return Err(ProviderUnavailableError())

        if user_id is not None:
            # Телефон занят — не отправляем SMS, но возвращаем тот же ответ.
            logger.info("registration_phone_taken", phone=input.phone)
            return Ok(RegistrationPhoneResponse(step="phone_otp_sent"))

        # 5. Обновление pre_auth (step=phone, phone_enc).
        step_result = await self._pre_auth.step_session(
            StepInput(pre_auth_id=pre_auth_id, step="phone", phone=input.phone)
        )
        if step_result.is_err:
            logger.warning("pre_auth_step_failed", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        # 6. Отправка SMS-OTP.
        otp_result = await self._otp.send_otp(
            SendOtpInput(pre_auth_id=pre_auth_id, channel="phone", destination=input.phone)
        )
        if otp_result.is_err:
            logger.error("otp_send_failed", pre_auth_id=pre_auth_id)
            return Err(ProviderUnavailableError())

        logger.info("registration_phone_otp_sent", pre_auth_id=pre_auth_id)
        return Ok(RegistrationPhoneResponse(step="phone_otp_sent"))
