"""Интеграционные тесты POST /api/v1/registration/phone (mock-адаптеры).

TestClient с context manager прогоняет lifespan: discover_modules/discover_routers
и wiring контрактов по AUTH_PROVIDER=mock (D-4). Сценарии — из specs/registration/phone.
"""

import pytest
from app.core.config import get_settings
from app.core.registry import module_registry
from app.core.result import Err, Ok, Result
from app.main import app
from app.modules.registration.errors import (
    FlowExpired,
    InvalidStep,
    ProviderUnavailableError,
    RateLimitError,
    RegistrationError,
)
from app.modules.registration.public_api import RegistrationPublicApiProtocol
from app.modules.registration.schemas import (
    PhoneRequest,
    RegistrationPhoneResponse,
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
    """Fake public API: возвращает заданный результат send_phone_otp()."""

    def __init__(self, result: Result[RegistrationPhoneResponse, RegistrationError]) -> None:
        self._result = result
        self.calls: list[tuple[PhoneRequest, str]] = []

    async def send_email_otp(
        self, input: object, ip: str, user_agent: str
    ) -> Result[object, object]:
        return Err(RegistrationError())

    async def verify_email_otp(
        self, input: object, pre_auth_id: str, ip: str
    ) -> Result[object, object]:
        return Err(RegistrationError())

    async def send_phone_otp(
        self, input: PhoneRequest, pre_auth_id: str
    ) -> Result[RegistrationPhoneResponse, RegistrationError]:
        self.calls.append((input, pre_auth_id))
        return self._result


def test_send_phone_otp_success(client: TestClient) -> None:
    """Успех: валидный телефон, cookie установлен → 201 + step='phone_otp_sent'."""
    fake_api = FakeRegistrationApi(Ok(RegistrationPhoneResponse(step="phone_otp_sent")))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    # Устанавливаем cookie reg_pre_auth (TestClient позволяет передать cookies).
    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone", json={"phone": "+79991234567"})

    assert response.status_code == 201
    body = response.json()
    assert body["step"] == "phone_otp_sent"


def test_send_phone_otp_missing_cookie(client: TestClient) -> None:
    """Cookie reg_pre_auth отсутствует → 403 flow_expired (до обращения к Use Case)."""
    response = client.post("/api/v1/registration/phone", json={"phone": "+79991234567"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "flow_expired"


def test_send_phone_otp_invalid_format(client: TestClient) -> None:
    """Некорректный формат телефона → 422 (валидация до входа в Use Case)."""
    response = client.post("/api/v1/registration/phone", json={"phone": "89991234567"})
    assert response.status_code == 422


def test_send_phone_otp_missing_field(client: TestClient) -> None:
    """Отсутствует поле phone → 422."""
    response = client.post("/api/v1/registration/phone", json={})
    assert response.status_code == 422


def test_send_phone_otp_flow_expired(client: TestClient) -> None:
    """Pre_auth истёк → 403 flow_expired."""
    fake_api = FakeRegistrationApi(Err(FlowExpired()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone", json={"phone": "+79991234567"})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "flow_expired"


def test_send_phone_otp_invalid_step(client: TestClient) -> None:
    """Неверный шаг pre_auth (email не подтверждён) → 409 invalid_step."""
    fake_api = FakeRegistrationApi(Err(InvalidStep()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone", json={"phone": "+79991234567"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_step"


def test_send_phone_otp_rate_limited(client: TestClient) -> None:
    """Rate-limit превышен → 429 rate_limited."""
    fake_api = FakeRegistrationApi(Err(RateLimitError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone", json={"phone": "+79991234567"})

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"


def test_send_phone_otp_provider_unavailable(client: TestClient) -> None:
    """Внешний сервис недоступен → 503 provider_unavailable."""
    fake_api = FakeRegistrationApi(Err(ProviderUnavailableError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/phone", json={"phone": "+79991234567"})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_unavailable"
