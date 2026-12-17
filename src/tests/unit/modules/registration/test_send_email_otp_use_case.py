"""Unit-тесты SendEmailOtpUseCase: Fake-порты, без БД и без HTTP (правило 13)."""

import asyncio

from app.core.result import Err, Ok, Result
from app.modules.otp.errors import OtpError
from app.modules.otp.errors import ProviderUnavailable as OtpProviderUnavailable
from app.modules.otp.schemas import SendOtpInput
from app.modules.pre_auth.errors import PreAuthError
from app.modules.pre_auth.schemas import CreateSessionInput, PreAuthSessionData
from app.modules.rate_limit.errors import RateLimitError, RateLimitExceeded
from app.modules.rate_limit.schemas import CheckLimitInput
from app.modules.registration.errors import ProviderUnavailableError
from app.modules.registration.errors import RateLimitError as RegRateLimitError
from app.modules.registration.schemas import EmailRequest, RegistrationEmailResponse
from app.modules.registration.use_cases.send_email_otp import SendEmailOtpUseCase


class FakeRateLimitApi:
    """Fake-порт rate_limit: возвращает заданный результат check_limit()."""

    def __init__(self, result: Result[None, RateLimitError]) -> None:
        self._result = result
        self.calls: list[CheckLimitInput] = []

    async def check_limit(self, input: CheckLimitInput) -> Result[None, RateLimitError]:
        self.calls.append(input)
        return self._result

    async def increment(self, input: object) -> Result[int, RateLimitError]:  # type: ignore[override]
        return Ok(1)

    async def block(self, input: object) -> Result[None, RateLimitError]:  # type: ignore[override]
        return Ok(None)

    async def is_blocked(self, scope: str, identifier: str) -> Result[bool, RateLimitError]:
        return Ok(False)

    async def unblock(self, input: object) -> Result[None, RateLimitError]:  # type: ignore[override]
        return Ok(None)


class FakeKeycloakAdminPort:
    """Fake-порт Keycloak Admin API: возвращает заданный user_id (или None)."""

    def __init__(self, user_id: str | None) -> None:
        self._user_id = user_id
        self.calls: list[str] = []

    async def find_user_by_email(self, email: str) -> str | None:
        self.calls.append(email)
        return self._user_id


class FakePreAuthApi:
    """Fake-порт pre_auth: возвращает заданный результат create_session()."""

    def __init__(self, result: Result[PreAuthSessionData, PreAuthError]) -> None:
        self._result = result
        self.calls: list[CreateSessionInput] = []

    async def create_session(
        self, input: CreateSessionInput
    ) -> Result[PreAuthSessionData, PreAuthError]:
        self.calls.append(input)
        return self._result

    async def get_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        return Err(PreAuthError())

    async def step_session(self, input: object) -> Result[None, PreAuthError]:  # type: ignore[override]
        return Ok(None)

    async def complete_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        return Err(PreAuthError())


class FakeOtpApi:
    """Fake-порт otp: возвращает заданный результат send_otp()."""

    def __init__(self, result: Result[None, OtpError]) -> None:
        self._result = result
        self.calls: list[SendOtpInput] = []

    async def send_otp(self, input: SendOtpInput) -> Result[None, OtpError]:
        self.calls.append(input)
        return self._result

    async def verify_otp(self, input: object) -> Result[None, OtpError]:  # type: ignore[override]
        return Ok(None)

    async def resend_otp(self, input: object) -> Result[None, OtpError]:  # type: ignore[override]
        return Ok(None)


def test_send_email_otp_success() -> None:
    """Успех: email свободен, pre_auth создан, OTP отправлен → Ok(step='email_otp_sent')."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(user_id=None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email",
                status="active",
                email=None,
                phone=None,
                login_hash=None,
                keycloak_sid=None,
            )
        )
    )
    otp = FakeOtpApi(Ok(None))

    # Ключ задан: identifier email — HMAC-SHA256, не открытый email.
    use_case = SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp, hmac_key="test-key")
    result = asyncio.run(
        use_case.execute(
            EmailRequest(email="user@company.ru"),
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
    )

    assert result.is_ok
    assert isinstance(result.value, RegistrationEmailResponse)
    assert result.value.step == "email_otp_sent"
    assert result.value.pre_auth_id == "test-uuid"  # pre_auth_id возвращается в DTO
    assert len(rate_limit.calls) == 2  # email + ip
    # Identifier email — HMAC (не открытый email); identifier ip — открытый.
    from app.core.hashing import hmac_identifier

    email_call = next(c for c in rate_limit.calls if c.operation == "email")
    assert email_call.identifier == hmac_identifier("user@company.ru", "test-key")
    assert "user@company.ru" not in email_call.identifier
    ip_call = next(c for c in rate_limit.calls if c.operation == "ip:flows")
    assert ip_call.identifier == "1.2.3.4"
    assert keycloak_admin.calls == ["user@company.ru"]
    assert len(pre_auth.calls) == 1
    assert len(otp.calls) == 1


def test_send_email_otp_email_taken() -> None:
    """Email занят: Keycloak вернул user_id → Ok без отправки OTP (user enumeration)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(user_id="keycloak-user-123")
    pre_auth = FakePreAuthApi(Err(PreAuthError()))
    otp = FakeOtpApi(Err(OtpProviderUnavailable()))

    use_case = SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            EmailRequest(email="taken@company.ru"),
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
    )

    assert result.is_ok
    assert result.value.step == "email_otp_sent"
    # pre_auth_id=None — сессия не создаётся, cookie не ставится.
    assert result.value.pre_auth_id is None
    # OTP не отправлен (email занят).
    assert len(otp.calls) == 0
    # Pre_auth не создан (email занят).
    assert len(pre_auth.calls) == 0


def test_send_email_otp_rate_limited_email() -> None:
    """Rate-limit на email превышен: Err(RateLimitError) до походов в Keycloak/Valkey."""
    rate_limit = FakeRateLimitApi(Err(RateLimitExceeded()))
    keycloak_admin = FakeKeycloakAdminPort(user_id=None)
    pre_auth = FakePreAuthApi(Err(PreAuthError()))
    otp = FakeOtpApi(Err(OtpProviderUnavailable()))

    use_case = SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            EmailRequest(email="user@company.ru"),
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
    )

    assert result.is_err
    assert isinstance(result.error, RegRateLimitError)
    # Keycloak/Valkey не вызваны (rate-limit сработал первым).
    assert len(keycloak_admin.calls) == 0
    assert len(pre_auth.calls) == 0
    assert len(otp.calls) == 0


def test_send_email_otp_rate_limited_ip() -> None:
    """Rate-limit на IP превышен: Err(RateLimitError) после email-лимита."""

    # Первый вызов (email) — успех, второй (ip) — превышение.
    class TwoStepRateLimit:
        def __init__(self) -> None:
            self.calls: list[CheckLimitInput] = []
            self.call_count = 0

        async def check_limit(self, input: CheckLimitInput) -> Result[None, RateLimitError]:
            self.calls.append(input)
            self.call_count += 1
            if self.call_count == 2:  # второй вызов (ip) — превышение.
                return Err(RateLimitExceeded())
            return Ok(None)

        async def increment(self, input: object) -> Result[int, RateLimitError]:  # type: ignore[override]
            return Ok(1)

        async def block(self, input: object) -> Result[None, RateLimitError]:  # type: ignore[override]
            return Ok(None)

        async def is_blocked(self, scope: str, identifier: str) -> Result[bool, RateLimitError]:
            return Ok(False)

        async def unblock(self, input: object) -> Result[None, RateLimitError]:  # type: ignore[override]
            return Ok(None)

    rate_limit = TwoStepRateLimit()
    keycloak_admin = FakeKeycloakAdminPort(user_id=None)
    pre_auth = FakePreAuthApi(Err(PreAuthError()))
    otp = FakeOtpApi(Err(OtpProviderUnavailable()))

    use_case = SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            EmailRequest(email="user@company.ru"),
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
    )

    assert result.is_err
    assert isinstance(result.error, RegRateLimitError)
    # Keycloak/Valkey не вызваны (rate-limit на IP сработал).
    assert len(keycloak_admin.calls) == 0
    assert len(pre_auth.calls) == 0


def test_send_email_otp_pre_auth_failed() -> None:
    """Pre_auth не создан (Valkey недоступен): Err(ProviderUnavailableError)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(user_id=None)
    pre_auth = FakePreAuthApi(Err(PreAuthError()))
    otp = FakeOtpApi(Err(OtpProviderUnavailable()))

    use_case = SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            EmailRequest(email="user@company.ru"),
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
    )

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
    # OTP не отправлен (pre_auth не создан).
    assert len(otp.calls) == 0


def test_send_email_otp_otp_send_failed() -> None:
    """OTP не отправлен (Keycloak/Valkey недоступен): Err(ProviderUnavailableError)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(user_id=None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email",
                status="active",
                email=None,
                phone=None,
                login_hash=None,
                keycloak_sid=None,
            )
        )
    )
    otp = FakeOtpApi(Err(OtpProviderUnavailable()))

    use_case = SendEmailOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            EmailRequest(email="user@company.ru"),
            ip="1.2.3.4",
            user_agent="Mozilla/5.0",
        )
    )

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
