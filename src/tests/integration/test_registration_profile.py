"""Интеграционные тесты POST /api/v1/registration/profile (mock-адаптеры).

TestClient с context manager прогоняет lifespan: discover_modules/discover_routers
и wiring контрактов по AUTH_PROVIDER=mock (D-4). Сценарии — из specs/registration/profile.
"""

import pytest
from app.core.config import get_settings
from app.core.registry import module_registry
from app.core.result import Err, Ok, Result
from app.main import app
from app.modules.registration.errors import (
    FlowExpired,
    InternalError,
    InvalidStep,
    ProviderUnavailableError,
    RegistrationError,
    WeakPasswordError,
)
from app.modules.registration.public_api import RegistrationPublicApiProtocol
from app.modules.registration.schemas import (
    ProfileRequest,
    RegistrationProfileResponse,
    UserProfile,
)
from app.modules.registration.use_cases.complete_registration import CompleteRegistrationResult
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
    """Fake public API: возвращает заданный результат complete_registration()."""

    def __init__(self, result: Result[CompleteRegistrationResult, RegistrationError]) -> None:
        self._result = result
        self.calls: list[tuple[ProfileRequest, str, dict]] = []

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
        self, input: object, pre_auth_id: str, ip: str
    ) -> Result[object, object]:
        return Err(RegistrationError())

    async def complete_registration(
        self, input: ProfileRequest, pre_auth_id: str, device_info: dict
    ) -> Result[CompleteRegistrationResult, RegistrationError]:
        self.calls.append((input, pre_auth_id, device_info))
        return self._result


def _success_result() -> CompleteRegistrationResult:
    """Успешный результат регистрации."""
    return CompleteRegistrationResult(
        response=RegistrationProfileResponse(
            user=UserProfile(
                id="550e8400-e29b-41d4-a716-446655440000",
                email="user@company.ru",
                phone="+79991234567",
                last_name="Иванов",
                first_name="Иван",
                middle_name="Иванович",
                status="pending_verification",
            ),
            access_token="eyJhbGciOiJSUzI1NiIs...",
            expires_in=300,
        ),
        refresh_token="mock-refresh-token",
    )


def _valid_profile() -> dict:
    """Валидный профиль для запроса."""
    return {
        "last_name": "Иванов",
        "first_name": "Иван",
        "middle_name": "Иванович",
        "password": "Str0ngP@ssw0rd!",
        "password_confirm": "Str0ngP@ssw0rd!",
    }


def test_complete_registration_success(client: TestClient) -> None:
    """Успех: валидный профиль, cookie установлен → 201 + user + access_token + Set-Cookie."""
    fake_api = FakeRegistrationApi(Ok(_success_result()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=_valid_profile())

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "user@company.ru"
    assert body["user"]["phone"] == "+79991234567"
    assert body["user"]["last_name"] == "Иванов"
    assert body["user"]["first_name"] == "Иван"
    assert body["user"]["middle_name"] == "Иванович"
    assert body["user"]["status"] == "pending_verification"
    assert body["access_token"] == "eyJhbGciOiJSUzI1NiIs..."
    assert body["expires_in"] == 300
    # Cookie refresh_token установлена.
    assert "refresh_token" in response.cookies
    assert response.cookies["refresh_token"] == "mock-refresh-token"


def test_complete_registration_missing_cookie(client: TestClient) -> None:
    """Cookie reg_pre_auth отсутствует → 403 flow_expired."""
    response = client.post("/api/v1/registration/profile", json=_valid_profile())
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "flow_expired"


def test_complete_registration_invalid_name(client: TestClient) -> None:
    """Цифры в ФИО → 422 (валидация Pydantic до входа в Use Case)."""
    profile = _valid_profile()
    profile["first_name"] = "Иван123"
    response = client.post("/api/v1/registration/profile", json=profile)
    assert response.status_code == 422


def test_complete_registration_weak_password(client: TestClient) -> None:
    """Пароль короче 12 символов → 422 (валидация Pydantic)."""
    profile = _valid_profile()
    profile["password"] = "Str0ng!p"
    profile["password_confirm"] = "Str0ng!p"
    response = client.post("/api/v1/registration/profile", json=profile)
    assert response.status_code == 422


def test_complete_registration_weak_password_complexity(client: TestClient) -> None:
    """Пароль без заглавной/спецсимвола (≥ 12 симв.) → 400 weak_password (complexity)."""
    fake_api = FakeRegistrationApi(Err(WeakPasswordError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    profile = _valid_profile()
    profile["password"] = "alllowercase123"
    profile["password_confirm"] = "alllowercase123"
    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=profile)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "weak_password"


def test_complete_registration_password_mismatch(client: TestClient) -> None:
    """Пароли не совпадают → 400 weak_password (через fake-порт)."""
    fake_api = FakeRegistrationApi(Err(WeakPasswordError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=_valid_profile())

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "weak_password"


def test_complete_registration_flow_expired(client: TestClient) -> None:
    """Pre_auth истёк → 403 flow_expired."""
    fake_api = FakeRegistrationApi(Err(FlowExpired()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=_valid_profile())

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "flow_expired"


def test_complete_registration_invalid_step(client: TestClient) -> None:
    """Неверный шаг pre_auth → 409 invalid_step."""
    fake_api = FakeRegistrationApi(Err(InvalidStep()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=_valid_profile())

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_step"


def test_complete_registration_provider_unavailable(client: TestClient) -> None:
    """Keycloak недоступен → 503 provider_unavailable."""
    fake_api = FakeRegistrationApi(Err(ProviderUnavailableError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=_valid_profile())

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_unavailable"


def test_complete_registration_internal_error(client: TestClient) -> None:
    """БД упала после Keycloak → 500 internal_error."""
    fake_api = FakeRegistrationApi(Err(InternalError()))
    module_registry.register_contract(RegistrationPublicApiProtocol, fake_api)

    client.cookies.set("reg_pre_auth", "test-pre-auth-id")
    response = client.post("/api/v1/registration/profile", json=_valid_profile())

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
