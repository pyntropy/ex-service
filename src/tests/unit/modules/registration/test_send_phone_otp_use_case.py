"""Unit-тесты SendPhoneOtpUseCase: Fake-порты, без БД и без HTTP (правило 13)."""

import asyncio

from app.core.result import Err, Ok, Result
from app.modules.otp.errors import OtpError
from app.modules.otp.schemas import SendOtpInput
from app.modules.pre_auth.errors import PreAuthError, PreAuthExpired
from app.modules.pre_auth.schemas import PreAuthSessionData, StepInput
from app.modules.rate_limit.errors import RateLimitError, RateLimitExceeded
from app.modules.rate_limit.schemas import CheckLimitInput
from app.modules.registration.errors import (
    FlowExpired,
    InvalidStep,
    ProviderUnavailableError,
)
from app.modules.registration.errors import (
    RateLimitError as RegRateLimitError,
)
from app.modules.registration.schemas import PhoneRequest, RegistrationPhoneResponse
from app.modules.registration.use_cases.send_phone_otp import SendPhoneOtpUseCase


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
    """Fake-порт KeycloakAdminPort: возвращает заданный результат find_user_by_phone()."""

    def __init__(self, user_id: str | None) -> None:
        self._user_id = user_id
        self.calls: list[str] = []

    async def find_user_by_email(self, email: str) -> str | None:
        return None

    async def find_user_by_phone(self, phone: str) -> str | None:
        self.calls.append(phone)
        return self._user_id


class FakePreAuthApi:
    """Fake-порт pre_auth: возвращает заданные результаты get_session() и step_session()."""

    def __init__(
        self,
        get_result: Result[PreAuthSessionData, PreAuthError],
        step_result: Result[None, PreAuthError],
    ) -> None:
        self._get_result = get_result
        self._step_result = step_result
        self.get_calls: list[str] = []
        self.step_calls: list[StepInput] = []

    async def get_session(self, pre_auth_id: str) -> Result[PreAuthSessionData, PreAuthError]:
        self.get_calls.append(pre_auth_id)
        return self._get_result

    async def step_session(self, input: StepInput) -> Result[None, PreAuthError]:
        self.step_calls.append(input)
        return self._step_result

    async def create_session(self, input: object) -> Result[PreAuthSessionData, PreAuthError]:  # type: ignore[override]
        return Err(PreAuthError())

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


def test_send_phone_otp_success() -> None:
    """Успех: телефон свободен, pre_auth активен, step=email_verified → Ok(step='phone_otp_sent')"""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email_verified",
                status="active",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    # Ключ задан: identifier телефона — HMAC-SHA256, не открытый телефон.
    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp, hmac_key="test-key")
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_ok
    assert isinstance(result.value, RegistrationPhoneResponse)
    assert result.value.step == "phone_otp_sent"
    assert len(rate_limit.calls) == 1
    # Identifier телефона — HMAC (не открытый телефон).
    from app.core.hashing import hmac_identifier

    phone_call = rate_limit.calls[0]
    assert phone_call.identifier == hmac_identifier("+79991234567", "test-key")
    assert "+79991234567" not in phone_call.identifier
    assert len(keycloak_admin.calls) == 1
    assert len(pre_auth.get_calls) == 1
    assert len(pre_auth.step_calls) == 1
    assert len(otp.calls) == 1


def test_send_phone_otp_pre_auth_expired() -> None:
    """Pre_auth истёк: Err(FlowExpired) до rate-limit и Keycloak."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(Err(PreAuthExpired()), Ok(None))
    otp = FakeOtpApi(Ok(None))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_err
    assert isinstance(result.error, FlowExpired)
    # Rate-limit и Keycloak не вызваны (pre_auth истёк).
    assert len(rate_limit.calls) == 0
    assert len(keycloak_admin.calls) == 0


def test_send_phone_otp_pre_auth_not_active() -> None:
    """Pre_auth status != active: Err(FlowExpired)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email_verified",
                status="completed",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_err
    assert isinstance(result.error, FlowExpired)


def test_send_phone_otp_invalid_step() -> None:
    """Pre_auth step != email_verified: Err(InvalidStep)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email",
                status="active",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_err
    assert isinstance(result.error, InvalidStep)


def test_send_phone_otp_rate_limited() -> None:
    """Rate-limit превышен: Err(RateLimitError) до Keycloak."""
    rate_limit = FakeRateLimitApi(Err(RateLimitExceeded()))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email_verified",
                status="active",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_err
    assert isinstance(result.error, RegRateLimitError)
    # Keycloak не вызван (rate-limit сработал первым).
    assert len(keycloak_admin.calls) == 0


def test_send_phone_otp_phone_taken() -> None:
    """Телефон занят: Ok(step='phone_otp_sent') без отправки SMS (user enumeration закрыт)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort("user-id-123")
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email_verified",
                status="active",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_ok
    assert result.value.step == "phone_otp_sent"
    # Keycloak вызван, но SMS не отправлена (телефон занят).
    assert len(keycloak_admin.calls) == 1
    assert len(pre_auth.step_calls) == 0
    assert len(otp.calls) == 0


def test_send_phone_otp_step_session_failed() -> None:
    """Ошибка при обновлении pre_auth: Err(ProviderUnavailableError)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email_verified",
                status="active",
            )
        ),
        Err(PreAuthError()),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)


def test_send_phone_otp_send_otp_failed() -> None:
    """Ошибка при отправке SMS: Err(ProviderUnavailableError)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    keycloak_admin = FakeKeycloakAdminPort(None)
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email_verified",
                status="active",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Err(OtpError()))

    use_case = SendPhoneOtpUseCase(rate_limit, keycloak_admin, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            PhoneRequest(phone="+79991234567"),
            pre_auth_id="test-uuid",
        )
    )

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
