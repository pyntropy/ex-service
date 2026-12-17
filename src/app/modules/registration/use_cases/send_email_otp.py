"""Use Case: запрос email-OTP для регистрации (1 файл = 1 действие).

Сценарий: rate-limit → проверка занятости email в Keycloak → создание pre_auth →
отправка email-OTP (email-канал — отдельный change, пока заглушка).
User enumeration закрыт: занятый email возвращает тот же ответ, что и свободный.
"""

import structlog
from app.core.hashing import hmac_identifier
from app.core.result import Err, Ok, Result
from app.modules.otp.public_api import OtpPublicApiProtocol
from app.modules.otp.schemas import SendOtpInput
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol
from app.modules.pre_auth.schemas import CreateSessionInput
from app.modules.rate_limit.public_api import RateLimitPublicApiProtocol
from app.modules.rate_limit.schemas import CheckLimitInput
from app.modules.registration.errors import ProviderUnavailableError
from app.modules.registration.errors import RateLimitError as RegRateLimitError
from app.modules.registration.ports import KeycloakAdminPort
from app.modules.registration.schemas import EmailRequest, RegistrationEmailResponse

logger = structlog.get_logger()


class SendEmailOtpUseCase:
    """Сценарий запроса email-OTP для регистрации."""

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
            keycloak_admin: порт Keycloak Admin API (проверка занятости email).
            pre_auth: публичный API модуля pre_auth (создание anonymous-сессии).
            otp: публичный API модуля otp (отправка email-OTP).
            hmac_key: секретный ключ HMAC для идентификатора email
                (RATE_LIMIT_HMAC_KEY); None — fail-open (dev).
        """
        self._rate_limit = rate_limit
        self._keycloak_admin = keycloak_admin
        self._pre_auth = pre_auth
        self._otp = otp
        self._hmac_key = hmac_key

    async def execute(
        self, input: EmailRequest, ip: str, user_agent: str
    ) -> Result[RegistrationEmailResponse, ProviderUnavailableError | RegRateLimitError]:
        """Выполняет сценарий запроса email-OTP.

        Args:
            input: email пользователя (валидация уже сделана Pydantic в router).
            ip: IP-адрес клиента (для rate-limit на IP и pre_auth).
            user_agent: User-Agent клиента (для pre_auth).

        Returns:
            Ok(RegistrationEmailResponse) при успехе (email свободен или занят —
            ответ одинаковый, user enumeration закрыт); Err(ProviderUnavailable)
            если Keycloak/Valkey недоступны; Err(RateLimitError) при превышении
            лимита.
        """
        # 1. Rate-limit: ≤ 3 OTP/час на email, ≤ 5 pre_auth/час на IP.
        # Идентификатор email — HMAC-SHA256 (RATE_LIMIT_HMAC_KEY); без ключа
        # (dev) — fail-open: открытый email (не ломает dev-режим).
        email_hash = hmac_identifier(input.email, self._hmac_key)
        rate_result = await self._rate_limit.check_limit(
            CheckLimitInput(operation="email", identifier=email_hash)
        )
        if rate_result.is_err:
            logger.warning("registration_rate_limited", email_hash=email_hash, reason="email")
            return Err(RegRateLimitError())

        ip_rate_result = await self._rate_limit.check_limit(
            CheckLimitInput(operation="ip:flows", identifier=ip)
        )
        if ip_rate_result.is_err:
            logger.warning("registration_rate_limited", ip=ip, reason="ip")
            return Err(RegRateLimitError())

        # 2. Проверка занятости email в Keycloak.
        user_id = await self._keycloak_admin.find_user_by_email(input.email)

        if user_id is not None:
            # Email занят: не отправляем OTP, но возвращаем тот же ответ (user enumeration).
            # pre_auth-сессия не создаётся — cookie не ставится (pre_auth_id=None).
            logger.info("registration_email_taken", email_hash=email_hash)
            return Ok(RegistrationEmailResponse(step="email_otp_sent", pre_auth_id=None))

        # 3. Создание pre_auth-сессии (Valkey).
        session_result = await self._pre_auth.create_session(
            CreateSessionInput(
                type="registration",
                ip=ip,
                user_agent=user_agent,
            )
        )
        if session_result.is_err:
            logger.warning(
                "pre_auth_create_failed",
                email=input.email,
                reason=session_result.error.code,
            )
            return Err(ProviderUnavailableError())

        session = session_result.value

        # 4. Отправка email-OTP (email-канал — отдельный change, пока заглушка).
        # TODO: Keycloak email-verify — отдельный change (см. otp/use_cases/send_otp.py:63).
        otp_result = await self._otp.send_otp(
            SendOtpInput(
                pre_auth_id=session.pre_auth_id,
                channel="email",
                destination=input.email,
            )
        )
        if otp_result.is_err:
            logger.warning(
                "otp_send_failed",
                pre_auth_id=session.pre_auth_id,
                reason=otp_result.error.code,
            )
            return Err(ProviderUnavailableError())

        logger.info(
            "registration_email_otp_sent",
            pre_auth_id=session.pre_auth_id,
            email=input.email,
        )
        return Ok(
            RegistrationEmailResponse(
                step="email_otp_sent",
                pre_auth_id=session.pre_auth_id,
            )
        )
