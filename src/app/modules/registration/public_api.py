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
from app.modules.otp.public_api import OtpPublicApiProtocol
from app.modules.pre_auth.public_api import PreAuthPublicApiProtocol
from app.modules.rate_limit.public_api import RateLimitPublicApiProtocol
from app.modules.registration.errors import RegistrationError
from app.modules.registration.ports import KeycloakAdminPort
from app.modules.registration.schemas import EmailRequest, RegistrationEmailResponse
from app.modules.registration.use_cases.send_email_otp import SendEmailOtpUseCase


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


class RegistrationPublicApi:
    """Реализация RegistrationPublicApiProtocol: делегирует Use Case."""

    def __init__(
        self,
        send_email_otp_use_case: SendEmailOtpUseCase,
    ) -> None:
        """Сохраняет Use Cases (инжект через конструктор, D-4).

        Args:
            send_email_otp_use_case: сценарий запроса email-OTP.
        """
        self._send_email_otp_use_case = send_email_otp_use_case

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


def create_registration_public_api(
    rate_limit: RateLimitPublicApiProtocol,
    keycloak_admin: KeycloakAdminPort,
    pre_auth: PreAuthPublicApiProtocol,
    otp: OtpPublicApiProtocol,
) -> RegistrationPublicApi:
    """Фабрика для composition root: собирает Use Cases с инжектом портов.

    Args:
        rate_limit: порт rate-limit.
        keycloak_admin: порт Keycloak Admin API.
        pre_auth: публичный API модуля pre_auth.
        otp: публичный API модуля otp.

    Returns:
        RegistrationPublicApi: готовый к регистрации в ModuleRegistry экземпляр.
    """
    return RegistrationPublicApi(
        SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp),
    )
