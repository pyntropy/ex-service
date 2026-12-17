"""Интеграционные тесты POST /api/v1/registration/phone/verify (mock-адаптеры).

TestClient с context manager прогоняет lifespan: discover_modules/discover_routers
и wiring контрактов по AUTH_PROVIDER=mock (D-4). Сценарии — из specs/registration/phone-verify.
"""

import pytest
from app.core.config import get_settings
from app.core.registry import module_registry
from app.core.result import Err, Ok, Result
from app.main import app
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
from app.modules.registration.public_api import RegistrationPublicApiProtocol
from app.modules.registration.schemas import (
    OtpCodeRequest,
    RegistrationPhoneVerifyResponse,
)
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    """TestClient с mock-провайдером: AUTH_PROVIDER=mock и свежие настройки.

    get_settings закэширован lru_cache — cache_clear до и после, чтобы
    настройки читались уже с переопределённым env.
    """
    monkeypatch.setenv("AUTH_PROVIDER", "mock")
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


class FakeRegistrationApi:
    """Fake public API: возвращает заданный результат verify_phone_otp()."""

    def __init__(self, result: Result[RegistrationPhoneVerifyResponse, RegistrationError]) -> None:
        self._result = result
        self.calls: list[tuple[OtpCodeRequest, str, str]] = []

    async def send_email_otp(
        self, input: object, ip: str, user_agent: str
    ) -> Result[object, object]:
        return Err(RegistrationError())

    async def verify_email_otp(
        self, input: object, pre_auth_id: str, ip: str
    ) -> Result[object, object]:
        return Err(RegistrationError())

    async def send_phone_otp(self, input: object, pre_auth_id: str) -> Result[object, object]:
        return Err(RegistrationError())

    async def verify_phone_otp(
        self, input: OtpCodeRequest, pre_auth_id: str, ip: str
    ) -> Result[RegistrationPhoneVerifyResponse, RegistrationError]:
        self.calls.append((input, pre_auth_id, ip))
        return self._result


def test_verify_phone_otp_success(client: TestClient) -> None:
    """Успех: верный код, cookie установлен → 200 + step='profile'."""
    fake_api = FakeRegistrationApi(Ok(RegistrationPhoneVerifyResponse(step="profile")))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    # Устанавливаем cookie reg_pre_auth (TestClient позволяет передать cookies).
    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 200
    body = response.json()
    assert body["step"] == "profile"


def test_verify_phone_otp_missing_cookie(client: TestClient) -> None:
    """Cookie reg_pre_auth отсутствует → 403 flow_expired (до обращения к Use Case)."""
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "flow_expired"


def test_verify_phone_otp_invalid_format(client: TestClient) -> None:
    """Некорректный формат кода → 422 (валидация до входа в Use Case)."""
    response = client.post("/api/v1/registration/phone/verify", json={"code": "abc"})
    assert response.status_code == 422


def test_verify_phone_otp_missing_field(client: TestClient) -> None:
    """Отсутствует поле code → 422."""
    response = client.post("/api/v1/registration/phone/verify", json={})
    assert response.status_code == 422


def test_verify_phone_otp_flow_expired(client: TestClient) -> None:
    """Pre_auth истёк → 403 flow_expired."""
    fake_api = FakeRegistrationApi(Err(FlowExpired()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "flow_expired"


def test_verify_phone_otp_invalid_step(client: TestClient) -> None:
    """Неверный шаг pre_auth → 409 invalid_step."""
    fake_api = FakeRegistrationApi(Err(InvalidStep()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_step"


def test_verify_phone_otp_invalid_otp(client: TestClient) -> None:
    """Неверный OTP-код → 401 invalid_otp."""
    fake_api = FakeRegistrationApi(Err(InvalidOtp()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_otp"


def test_verify_phone_otp_otp_expired(client: TestClient) -> None:
    """OTP-код истёк → 410 otp_expired."""
    fake_api = FakeRegistrationApi(Err(OtpExpired()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 410
    assert response.json()["error"]["code"] == "otp_expired"


def test_verify_phone_otp_rate_limited(client: TestClient) -> None:
    """Rate-limit превышен → 429 rate_limited."""
    fake_api = FakeRegistrationApi(Err(RateLimitError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"


def test_verify_phone_otp_attempts_exceeded(client: TestClient) -> None:
    """Исчерпан лимит попыток OTP → 429 otp_attempts_exceeded."""
    fake_api = FakeRegistrationApi(Err(OtpAttemptsExceeded()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "otp_attempts_exceeded"


def test_verify_phone_otp_provider_unavailable(client: TestClient) -> None:
    """Внешний сервис недоступен → 503 provider_unavailable."""
    fake_api = FakeRegistrationApi(Err(ProviderUnavailableError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone/verify", json={"code": "123456"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_unavailable"
