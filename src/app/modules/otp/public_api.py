"""Публичный API модуля otp: единственная точка входа для других модулей (правило 2).

Контракт OtpPublicApiProtocol регистрируется в ModuleRegistry через
create_otp_public_api() в composition root (main.py): модуль не может
импортировать infrastructure с адаптерами, поэтому регистрация с инжектом
портов выполняется вне модуля (D-4).

Методы — обёртки над Use Cases: async, возвращают Result[T, DomainError],
не бросают исключений для ожидаемых ошибок (правило 5).
"""

from typing import Protocol, runtime_checkable

from app.core.result import Result
from app.modules.otp.errors import OtpError
from app.modules.otp.ports import EmailPort, OtpPort, SmsPort
from app.modules.otp.schemas import ResendOtpInput, SendOtpInput, VerifyOtpInput
from app.modules.otp.use_cases.resend_otp import ResendOtpUseCase
from app.modules.otp.use_cases.send_otp import SendOtpUseCase
from app.modules.otp.use_cases.verify_otp import VerifyOtpUseCase


@runtime_checkable
class OtpPublicApiProtocol(Protocol):
    """Контракт публичного API модуля otp."""

    async def send_otp(self, input: SendOtpInput) -> Result[None, OtpError]:
        """Генерирует и отправляет OTP-код (phone — SMS; email — Keycloak).

        Args:
            input: pre_auth_id, канал, назначение.

        Returns:
            Ok(None) при успехе; Err(ProviderUnavailable) если хранилище
            или SMS-шлюз недоступны.
        """
        ...

    async def verify_otp(self, input: VerifyOtpInput) -> Result[None, OtpError]:
        """Проверяет OTP-код: успех — удаляет запись; провал — attempts++.

        Args:
            input: pre_auth_id, канал, введённый код.

        Returns:
            Ok(None) при успехе; Err(InvalidOtpCode) при неверном коде;
            Err(MaxAttemptsExceeded) при исчерпании лимита; Err(OtpExpired)
            при истёкшем коде.
        """
        ...

    async def resend_otp(self, input: ResendOtpInput) -> Result[None, OtpError]:
        """Перезаписывает OTP-запись: новый код, attempts=0, TTL 5 мин.

        Args:
            input: pre_auth_id, канал, назначение.

        Returns:
            Ok(None) при успехе; Err(ProviderUnavailable) если хранилище
            или SMS-шлюз недоступны.
        """
        ...


class OtpPublicApi:
    """Реализация OtpPublicApiProtocol: делегирует Use Cases."""

    def __init__(
        self,
        send_use_case: SendOtpUseCase,
        verify_use_case: VerifyOtpUseCase,
        resend_use_case: ResendOtpUseCase,
    ) -> None:
        """Сохраняет Use Cases (инжект через конструктор, D-4).

        Args:
            send_use_case: сценарий отправки кода.
            verify_use_case: сценарий проверки кода.
            resend_use_case: сценарий повторной отправки.
        """
        self._send_use_case = send_use_case
        self._verify_use_case = verify_use_case
        self._resend_use_case = resend_use_case

    async def send_otp(self, input: SendOtpInput) -> Result[None, OtpError]:
        """Отправляет OTP-код (делегирование Use Case).

        Args:
            input: pre_auth_id, канал, назначение.

        Returns:
            Ok(None) либо Err с доменной ошибкой.
        """
        return await self._send_use_case.execute(input)

    async def verify_otp(self, input: VerifyOtpInput) -> Result[None, OtpError]:
        """Проверяет OTP-код (делегирование Use Case).

        Args:
            input: pre_auth_id, канал, введённый код.

        Returns:
            Ok(None) либо Err с доменной ошибкой.
        """
        return await self._verify_use_case.execute(input)

    async def resend_otp(self, input: ResendOtpInput) -> Result[None, OtpError]:
        """Перезаписывает OTP-запись (делегирование Use Case).

        Args:
            input: pre_auth_id, канал, назначение.

        Returns:
            Ok(None) либо Err с доменной ошибкой.
        """
        return await self._resend_use_case.execute(input)


def create_otp_public_api(port: OtpPort, sms: SmsPort, email: EmailPort) -> OtpPublicApi:
    """Фабрика для composition root: собирает Use Cases с инжектом портов.

    Args:
        port: адаптер хранилища (ValkeyOtpAdapter или MockOtpAdapter).
        sms: адаптер SMS-шлюза (MockSmsAdapter или боевой провайдер).
        email: адаптер email-шлюза (MockEmailAdapter или SmtpEmailAdapter).

    Returns:
        OtpPublicApi: готовый к регистрации в ModuleRegistry экземпляр.
    """
    return OtpPublicApi(
        SendOtpUseCase(port, sms, email),
        VerifyOtpUseCase(port),
        ResendOtpUseCase(port, sms, email),
    )
