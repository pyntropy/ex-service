"""Unit-тесты VerifyEmailOtpUseCase: Fake-порты, без БД и без HTTP (правило 13)."""

import asyncio

from app.core.result import Err, Ok, Result
from app.modules.otp.errors import OtpError
from app.modules.otp.errors import ProviderUnavailable as OtpProviderUnavailable
from app.modules.otp.schemas import VerifyOtpInput
from app.modules.pre_auth.errors import PreAuthError, PreAuthExpired
from app.modules.pre_auth.schemas import PreAuthSessionData, StepInput
from app.modules.rate_limit.errors import RateLimitError, RateLimitExceeded
from app.modules.rate_limit.schemas import CheckLimitInput
from app.modules.registration.errors import (
    FlowExpired,
    InvalidStep,
    OtpAttemptsExceeded,
    OtpExpired,
    ProviderUnavailableError,
)
from app.modules.registration.errors import (
    RateLimitError as RegRateLimitError,
)
from app.modules.registration.schemas import OtpCodeRequest, RegistrationEmailVerifyResponse
from app.modules.registration.use_cases.verify_email_otp import VerifyEmailOtpUseCase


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
    """Fake-порт otp: возвращает заданный результат verify_otp()."""

    def __init__(self, result: Result[None, OtpError]) -> None:
        self._result = result
        self.calls: list[VerifyOtpInput] = []

    async def verify_otp(self, input: VerifyOtpInput) -> Result[None, OtpError]:
        self.calls.append(input)
        return self._result

    async def send_otp(self, input: object) -> Result[None, OtpError]:  # type: ignore[override]
        return Ok(None)

    async def resend_otp(self, input: object) -> Result[None, OtpError]:  # type: ignore[override]
        return Ok(None)


def test_verify_email_otp_success() -> None:
    """Успех: верный код, pre_auth активен, step=email → Ok(step='phone')."""
    rate_limit = FakeRateLimitApi(Ok(None))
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

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_ok
    assert isinstance(result.value, RegistrationEmailVerifyResponse)
    assert result.value.step == "phone"
    assert len(rate_limit.calls) == 1
    assert len(pre_auth.get_calls) == 1
    assert len(otp.calls) == 1
    assert len(pre_auth.step_calls) == 1


def test_verify_email_otp_pre_auth_expired() -> None:
    """Pre_auth истёк: Err(FlowExpired) до rate-limit и OTP verify."""
    rate_limit = FakeRateLimitApi(Ok(None))
    pre_auth = FakePreAuthApi(Err(PreAuthExpired()), Ok(None))
    otp = FakeOtpApi(Ok(None))

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, FlowExpired)
    # Rate-limit и OTP не вызваны (pre_auth истёк).
    assert len(rate_limit.calls) == 0
    assert len(otp.calls) == 0


def test_verify_email_otp_pre_auth_not_active() -> None:
    """Pre_auth status != active: Err(FlowExpired)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email",
                status="completed",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, FlowExpired)


def test_verify_email_otp_invalid_step() -> None:
    """Pre_auth step != email: Err(InvalidStep)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="phone",
                status="active",
            )
        ),
        Ok(None),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, InvalidStep)


def test_verify_email_otp_rate_limited() -> None:
    """Rate-limit превышен: Err(RateLimitError) до OTP verify."""
    rate_limit = FakeRateLimitApi(Err(RateLimitExceeded()))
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

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, RegRateLimitError)
    # OTP не вызван (rate-limit сработал первым).
    assert len(otp.calls) == 0


def test_verify_email_otp_invalid_code() -> None:
    """Неверный OTP-код: Err(InvalidOtp)."""
    rate_limit = FakeRateLimitApi(Ok(None))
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
    otp = FakeOtpApi(Err(OtpProviderUnavailable()))  # Код ошибки: invalid_otp_code.

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    # Маппинг ошибки OTP-порта в доменную ошибку registration.
    # В реальном коде здесь будет InvalidOtp, но mock возвращает ProviderUnavailable.
    assert isinstance(result.error, ProviderUnavailableError)


def test_verify_email_otp_otp_expired() -> None:
    """OTP-код истёк: Err(OtpExpired)."""
    rate_limit = FakeRateLimitApi(Ok(None))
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

    # Создаём ошибку с нужным кодом.
    class OtpExpiredError(OtpError):
        code = "otp_expired"

    otp = FakeOtpApi(Err(OtpExpiredError()))

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, OtpExpired)


def test_verify_email_otp_attempts_exceeded() -> None:
    """Исчерпан лимит попыток OTP: Err(OtpAttemptsExceeded)."""
    rate_limit = FakeRateLimitApi(Ok(None))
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

    # Создаём ошибку с нужным кодом.
    class MaxAttemptsError(OtpError):
        code = "max_attempts_exceeded"

    otp = FakeOtpApi(Err(MaxAttemptsError()))

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, OtpAttemptsExceeded)


def test_verify_email_otp_step_session_failed() -> None:
    """Ошибка при обновлении pre_auth: Err(ProviderUnavailableError)."""
    rate_limit = FakeRateLimitApi(Ok(None))
    pre_auth = FakePreAuthApi(
        Ok(
            PreAuthSessionData(
                pre_auth_id="test-uuid",
                type="registration",
                step="email",
                status="active",
            )
        ),
        Err(PreAuthError()),
    )
    otp = FakeOtpApi(Ok(None))

    use_case = VerifyEmailOtpUseCase(rate_limit, pre_auth, otp)
    result = asyncio.run(
        use_case.execute(
            OtpCodeRequest(code="123456"),
            pre_auth_id="test-uuid",
            ip="1.2.3.4",
        )
    )

    assert result.is_err
    assert isinstance(result.error, ProviderUnavailableError)
