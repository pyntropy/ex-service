"""Публичный API модуля registration: единственная точка входа для других модулей (правило 2).

Контракт RegistrationPublicApiProtocol регистрируется в ModuleRegistry через
create_registration_public_api() в composition root (main.py): модуль не может
импортировать infrastructure с адаптерами, поэтому регистрация с инжектом
портов выполняется вне модуля (D-4).

Методы — обёртки над Use Cases: async, возвращают Result[T, DomainError],
не бросают исключений для ожидаемых ошибок (правило 5).
"""

from typing import Protocol, runtime_checkable

from app.core.result import Result
from app.modules.authz.ports import KeycloakPort
from app.modules.otp.public_api import OtpPublicApiProtocol
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol
from app.modules.rate_limit.public_api import RateLimitPublicApiProtocol
from app.modules.registration.errors import RegistrationError
from app.modules.registration.ports import KeycloakAdminPort
from app.modules.registration.schemas import (
    EmailRequest,
    OtpCodeRequest,
    PhoneRequest,
    ProfileRequest,
    RegistrationEmailResponse,
    RegistrationEmailVerifyResponse,
    RegistrationPhoneResponse,
    RegistrationPhoneVerifyResponse,
)
from app.modules.registration.use_cases.complete_registration import (
    CompleteRegistrationResult,
    CompleteRegistrationUseCase,
)
from app.modules.registration.use_cases.send_email_otp import SendEmailOtpUseCase
from app.modules.registration.use_cases.send_phone_otp import SendPhoneOtpUseCase
from app.modules.registration.use_cases.verify_email_otp import VerifyEmailOtpUseCase
from app.modules.registration.use_cases.verify_phone_otp import VerifyPhoneOtpUseCase
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


@runtime_checkable
class RegistrationPublicApiProtocol(Protocol):
    """Контракт публичного API модуля registration."""

    async def send_email_otp(
        self, input: EmailRequest, ip: str, user_agent: str
    ) -> Result[RegistrationEmailResponse, RegistrationError]:
        """Запрашивает email-OTP для регистрации.

        Args:
            input: email пользователя.
            ip: IP-адрес клиента (для rate-limit и pre_auth).
            user_agent: User-Agent клиента (для pre_auth).

        Returns:
            Ok(RegistrationEmailResponse) при успехе; Err с доменной ошибкой.
        """
        ...

    async def verify_email_otp(
        self, input: OtpCodeRequest, pre_auth_id: str, ip: str
    ) -> Result[RegistrationEmailVerifyResponse, RegistrationError]:
        """Подтверждает email-OTP для регистрации.

        Args:
            input: OTP-код.
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).
            ip: IP-адрес клиента (для rate-limit).

        Returns:
            Ok(RegistrationEmailVerifyResponse) при успехе; Err с доменной ошибкой.
        """
        ...

    async def send_phone_otp(
        self, input: PhoneRequest, pre_auth_id: str
    ) -> Result[RegistrationPhoneResponse, RegistrationError]:
        """Запрашивает SMS-OTP на телефон для регистрации.

        Args:
            input: телефон пользователя.
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).

        Returns:
            Ok(RegistrationPhoneResponse) при успехе; Err с доменной ошибкой.
        """
        ...

    async def verify_phone_otp(
        self, input: OtpCodeRequest, pre_auth_id: str, ip: str
    ) -> Result[RegistrationPhoneVerifyResponse, RegistrationError]:
        """Подтверждает SMS-OTP для регистрации.

        Args:
            input: OTP-код.
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).
            ip: IP-адрес клиента (для rate-limit).

        Returns:
            Ok(RegistrationPhoneVerifyResponse) при успехе; Err с доменной ошибкой.
        """
        ...

    async def complete_registration(
        self, input: ProfileRequest, pre_auth_id: str, device_info: dict
    ) -> Result[CompleteRegistrationResult, RegistrationError]:
        """Завершает регистрацию: профиль и пароль.

        Args:
            input: ФИО и пароль пользователя.
            pre_auth_id: идентификатор pre_auth-сессии (из cookie).
            device_info: информация об устройстве (user_agent, ip_address).

        Returns:
            Ok(CompleteRegistrationResult) при успехе (профиль + refresh_token);
            Err с доменной ошибкой.
        """
        ...


class RegistrationPublicApi:
    """Реализация RegistrationPublicApiProtocol: делегирует Use Cases."""

    def __init__(
        self,
        send_email_otp_use_case: SendEmailOtpUseCase,
        verify_email_otp_use_case: VerifyEmailOtpUseCase,
        send_phone_otp_use_case: SendPhoneOtpUseCase,
        verify_phone_otp_use_case: VerifyPhoneOtpUseCase,
        complete_registration_use_case: CompleteRegistrationUseCase,
    ) -> None:
        """Сохраняет Use Cases (инжект через конструктор, D-4).

        Args:
            send_email_otp_use_case: сценарий запроса email-OTP.
            verify_email_otp_use_case: сценарий подтверждения email-OTP.
            send_phone_otp_use_case: сценарий запроса SMS-OTP на телефон.
            verify_phone_otp_use_case: сценарий подтверждения SMS-OTP.
            complete_registration_use_case: сценарий завершения регистрации.
        """
        self._send_email_otp_use_case = send_email_otp_use_case
        self._verify_email_otp_use_case = verify_email_otp_use_case
        self._send_phone_otp_use_case = send_phone_otp_use_case
        self._verify_phone_otp_use_case = verify_phone_otp_use_case
        self._complete_registration_use_case = complete_registration_use_case

    async def send_email_otp(
        self, input: EmailRequest, ip: str, user_agent: str
    ) -> Result[RegistrationEmailResponse, RegistrationError]:
        """Запрашивает email-OTP (делегирование Use Case).

        Args:
            input: email пользователя.
            ip: IP-адрес клиента.
            user_agent: User-Agent клиента.

        Returns:
            Ok(RegistrationEmailResponse) либо Err с доменной ошибкой.
        """
        return await self._send_email_otp_use_case.execute(input, ip, user_agent)

    async def verify_email_otp(
        self, input: OtpCodeRequest, pre_auth_id: str, ip: str
    ) -> Result[RegistrationEmailVerifyResponse, RegistrationError]:
        """Подтверждает email-OTP (делегирование Use Case).

        Args:
            input: OTP-код.
            pre_auth_id: идентификатор pre_auth-сессии.
            ip: IP-адрес клиента.

        Returns:
            Ok(RegistrationEmailVerifyResponse) либо Err с доменной ошибкой.
        """
        return await self._verify_email_otp_use_case.execute(input, pre_auth_id, ip)

    async def send_phone_otp(
        self, input: PhoneRequest, pre_auth_id: str
    ) -> Result[RegistrationPhoneResponse, RegistrationError]:
        """Запрашивает SMS-OTP на телефон (делегирование Use Case).

        Args:
            input: телефон пользователя.
            pre_auth_id: идентификатор pre_auth-сессии.

        Returns:
            Ok(RegistrationPhoneResponse) либо Err с доменной ошибкой.
        """
        return await self._send_phone_otp_use_case.execute(input, pre_auth_id)

    async def verify_phone_otp(
        self, input: OtpCodeRequest, pre_auth_id: str, ip: str
    ) -> Result[RegistrationPhoneVerifyResponse, RegistrationError]:
        """Подтверждает SMS-OTP (делегирование Use Case).

        Args:
            input: OTP-код.
            pre_auth_id: идентификатор pre_auth-сессии.
            ip: IP-адрес клиента.

        Returns:
            Ok(RegistrationPhoneVerifyResponse) либо Err с доменной ошибкой.
        """
        return await self._verify_phone_otp_use_case.execute(input, pre_auth_id, ip)

    async def complete_registration(
        self, input: ProfileRequest, pre_auth_id: str, device_info: dict
    ) -> Result[CompleteRegistrationResult, RegistrationError]:
        """Завершает регистрацию (делегирование Use Case).

        Args:
            input: ФИО и пароль пользователя.
            pre_auth_id: идентификатор pre_auth-сессии.
            device_info: информация об устройстве.

        Returns:
            Ok(CompleteRegistrationResult) либо Err с доменной ошибкой.
        """
        return await self._complete_registration_use_case.execute(input, pre_auth_id, device_info)


def create_registration_public_api(
    rate_limit: RateLimitPublicApiProtocol,
    keycloak_admin: KeycloakAdminPort,
    pre_auth: PreAuthPublicApiProtocol,
    otp: OtpPublicApiProtocol,
    keycloak: KeycloakPort,
    session_factory: async_sessionmaker[AsyncSession],
    hmac_key: str | None = None,
) -> RegistrationPublicApi:
    """Фабрика для composition root: собирает Use Cases с инжектом портов.

    Args:
        rate_limit: порт rate-limit.
        keycloak_admin: порт Keycloak Admin API.
        pre_auth: публичный API модуля pre_auth.
        otp: публичный API модуля otp.
        keycloak: порт IdP (password grant для завершения регистрации).
        session_factory: фабрика AsyncSession для UnitOfWork.
        hmac_key: секретный ключ HMAC для идентификаторов rate-limit
            (email/phone); None — fail-open (dev).

    Returns:
        RegistrationPublicApi: готовый к регистрации в ModuleRegistry экземпляр.
    """
    return RegistrationPublicApi(
        SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp, hmac_key),
        VerifyEmailOtpUseCase(rate_limit, pre_auth, otp),
        SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp, hmac_key),
        VerifyPhoneOtpUseCase(rate_limit, pre_auth, otp),
        CompleteRegistrationUseCase(pre_auth, keycloak_admin, keycloak, session_factory),
    )
