"""Интеграционные тесты POST /api/v1/authz/login (mock-адаптер, без Keycloak).

TestClient с context manager прогоняет lifespan: discover_modules/discover_routers
и wiring контрактов по AUTH_PROVIDER=mock (D-4). Сценарии — из specs/authz/login.
Сценарий «IdP не отвечает» смоделирован fake-порт-адаптером с Err(ProviderUnavailable);
сетевая недоступность самого Keycloak покрыта unit-тестом адаптера (таймаут → Err).
"""

import pytest
from app.core.config import get_settings
from app.core.registry import module_registry
from app.core.result import Err
from app.infrastructure.keycloak.mock_adapter import MOCK_LOGIN, MOCK_PASSWORD, MOCK_TOKENS
from app.main import app
from app.modules.authz.errors import ProviderUnavailable
from app.modules.authz.public_api import AuthzPublicApiProtocol
from app.modules.authz.schemas import LoginRequest, LoginResponse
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


def test_login_success(client: TestClient) -> None:
    """Валидные учётные данные → 200 и полное тело токенов IdP как есть."""
    response = client.post(
        "/api/v1/authz/login",
        json={"login": MOCK_LOGIN, "password": MOCK_PASSWORD},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["access_token"] == MOCK_TOKENS.access_token
    assert body["token_type"] == "Bearer"
    assert body["expires_in"] == 300
    assert body["refresh_token"] == MOCK_TOKENS.refresh_token


def test_login_wrong_password(client: TestClient) -> None:
    """Неверный пароль → 401 invalid_credentials (через fake-порт).

    MockKeycloakAdapter принимает любые учётные данные (registration/profile
    вызывает password grant сразу после создания пользователя), поэтому
    сценарий «IdP отклонил пароль» смоделирован fake-портом с Err(InvalidCredentials).
    """
    from app.modules.authz.errors import InvalidCredentials

    class RejectingApi:
        """Fake public API: отклоняет учётные данные."""

        async def login(self, request: LoginRequest) -> Err:
            return Err(InvalidCredentials())

    module_registry.register_contract(AuthzPublicApiProtocol, RejectingApi())
    response = client.post(
        "/api/v1/authz/login",
        json={"login": MOCK_LOGIN, "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_login_unknown_login(client: TestClient) -> None:
    """Неизвестный логин → 401 invalid_credentials (через fake-порт).

    См. test_login_wrong_password: mock принимает любые данные, сценарий
    смоделирован fake-портом.
    """
    from app.modules.authz.errors import InvalidCredentials

    class RejectingApi:
        """Fake public API: отклоняет учётные данные."""

        async def login(self, request: LoginRequest) -> Err:
            return Err(InvalidCredentials())

    module_registry.register_contract(AuthzPublicApiProtocol, RejectingApi())
    response = client.post(
        "/api/v1/authz/login",
        json={"login": "nobody", "password": "whatever"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_credentials"


def test_login_empty_password(client: TestClient) -> None:
    """Пустая строка пароля → 422 (валидация до обращения к IdP)."""
    response = client.post(
        "/api/v1/authz/login",
        json={"login": MOCK_LOGIN, "password": ""},
    )
    assert response.status_code == 422


def test_login_missing_fields(client: TestClient) -> None:
    """Отсутствуют поля login/password → 422."""
    response = client.post("/api/v1/authz/login", json={})
    assert response.status_code == 422


def test_login_provider_unavailable(client: TestClient) -> None:
    """IdP недоступен (Err(ProviderUnavailable)) → 503 provider_unavailable."""

    class UnavailableApi:
        """Fake public API: всегда «провайдер недоступен»."""

        async def login(self, request: LoginRequest) -> Err:
            return Err(ProviderUnavailable())

    # Перекрываем контракт на время теста; следующий клиент переподключит mock.
    module_registry.register_contract(AuthzPublicApiProtocol, UnavailableApi())
    response = client.post(
        "/api/v1/authz/login",
        json={"login": MOCK_LOGIN, "password": MOCK_PASSWORD},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_unavailable"


def test_login_unexpected_error_500(monkeypatch: pytest.MonkeyPatch) -> None:
    """Непредвиденная ошибка внутри сценария → 500 без утечки деталей."""
    monkeypatch.setenv("AUTH_PROVIDER", "mock")
    get_settings.cache_clear()

    class CrashingApi:
        """Fake public API: падает с непредвиденным исключением."""

        async def login(self, request: LoginRequest) -> LoginResponse:
            raise RuntimeError("boom-details")

    with TestClient(app, raise_server_exceptions=False) as crashing_client:
        module_registry.register_contract(AuthzPublicApiProtocol, CrashingApi())
        response = crashing_client.post(
            "/api/v1/authz/login",
            json={"login": "x", "password": "y"},
        )
    get_settings.cache_clear()

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "internal_error"
    # Детали исключения клиенту не раскрываются.
    assert "boom-details" not in response.text
