"""Integration-тесты эндпоинта POST /api/v1/registration/email.

TestClient с context manager прогоняет lifespan: discover_modules/discover_routers
и wiring контрактов по AUTH_PROVIDER=mock (D-4). Сценарии — из specs/registration/email.

Сценарий «Keycloak не отвечает» смоделирован fake-порт-адаптером с Err(ProviderUnavailable);
сетевая недоступность самого Keycloak покрыта unit-тестом адаптера (таймаут → Err).
"""

import pytest
from app.core.config import get_settings
from app.main import app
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


def test_registration_email_success(client: TestClient) -> None:
    """Успех: POST с валидным email → 201 + step='email_otp_sent'."""
    response = client.post("/api/v1/registration/email", json={"email": "user@company.ru"})

    assert response.status_code == 201
    assert response.json() == {"step": "email_otp_sent"}


def test_registration_email_invalid_format(client: TestClient) -> None:
    """Некорректный формат email: 422 validation_error (FastAPI валидация)."""
    response = client.post("/api/v1/registration/email", json={"email": "invalid-email"})

    assert response.status_code == 422
    # FastAPI возвращает 422 в стандартном формате (detail), не в RFC 7807.
    assert "detail" in response.json()


def test_registration_email_missing_field(client: TestClient) -> None:
    """Отсутствие поля email: 422 validation_error (FastAPI валидация)."""
    response = client.post("/api/v1/registration/email", json={})

    assert response.status_code == 422
    assert "detail" in response.json()
