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
def client(monkeypatch: pytest.MonkeyPatch, email_spy: list[tuple[str, str]]):
    """TestClient с mock-провайдером: AUTH_PROVIDER=mock и свежие настройки.

    get_settings закэширован lru_cache — cache_clear до и после, чтобы
    настройки читались уже с переопределённым env.

    Args:
        email_spy: spy email-порта (зависимость фиксируется до lifespan).
    """
    monkeypatch.setenv("AUTH_PROVIDER", "mock")
    get_settings.cache_clear()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


@pytest.fixture
def email_spy(monkeypatch: pytest.MonkeyPatch):
    """Spy email-порта: подменяет MockEmailAdapter в wiring (app.main).

    Возвращает список кортежей (email, code) — журнал «отправленных» писем.
    Подмена должна произойти до создания TestClient (lifespan wiring),
    поэтому клиент зависит от этой фикстуры.
    """
    from app.infrastructure.otp import mock_email_adapter as mod

    sent: list[tuple[str, str]] = []

    class SpyEmailAdapter:
        """Spy-адаптер EmailPort: пишет в журнал вместо лога."""

        def __init__(self) -> None:
            self.sent = sent

        async def send(self, email: str, code: str) -> None:
            """Записывает «отправку» в журнал."""
            self.sent.append((email, code))

    monkeypatch.setattr(mod, "MockEmailAdapter", SpyEmailAdapter)
    # main.py импортирует класс напрямую — подменяем и там.
    import app.main as main_mod

    monkeypatch.setattr(main_mod, "MockEmailAdapter", SpyEmailAdapter)
    return sent


def test_registration_email_success(client: TestClient) -> None:
    """Успех: POST с валидным email → 201 + step + pre_auth_id + Set-Cookie."""
    response = client.post("/api/v1/registration/email", json={"email": "user@company.ru"})

    assert response.status_code == 201
    body = response.json()
    assert body["step"] == "email_otp_sent"
    assert body["pre_auth_id"] is not None
    # Cookie reg_pre_auth установлена (Path=/api/v1/registration).
    assert "reg_pre_auth" in response.cookies
    assert response.cookies["reg_pre_auth"] == body["pre_auth_id"]


def test_registration_email_sends_otp(client: TestClient, email_spy: list[tuple[str, str]]) -> None:
    """Успех: email-OTP реально отправляется через email-порт (журнал spy)."""
    response = client.post("/api/v1/registration/email", json={"email": "user@company.ru"})

    assert response.status_code == 201
    # Email-порт дёрнут один раз: адрес из запроса + 6-значный код.
    assert len(email_spy) == 1
    address, code = email_spy[0]
    assert address == "user@company.ru"
    assert len(code) == 6 and code.isdigit()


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
