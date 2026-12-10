"""Unit-тесты конфигурации сервиса (fail-fast, D-06/CFG-01/CFG-02).

Тесты конструируют Settings(_env_file=None), чтобы локальный src/.env
не влиял на результат; обязательные env выставляются autouse-fixture
из conftest.py.
"""

import pytest
from app.core.config import Settings, get_settings
from pydantic import ValidationError


def test_missing_ex_db_url_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без EX_DB_URL Settings не создаётся (fail-fast, CFG-02).

    Pydantic сообщает об ошибке по имени поля модели (ex_db_url),
    а не по имени переменной окружения — проверяем имя поля.
    """
    monkeypatch.delenv("EX_DB_URL", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)
    assert "ex_db_url" in str(exc_info.value)


def test_missing_valkey_url_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Без VALKEY_URL Settings не создаётся (fail-fast, CFG-02)."""
    monkeypatch.delenv("VALKEY_URL", raising=False)
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)
    assert "valkey_url" in str(exc_info.value)


def test_settings_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """С обоими обязательными env поля заполнены из env."""
    monkeypatch.setenv("EX_DB_URL", "postgresql+asyncpg://test:test@localhost:15432/test")
    monkeypatch.setenv("VALKEY_URL", "redis://:test@localhost:16379/0")
    settings = Settings(_env_file=None)
    assert (
        settings.ex_db_url.get_secret_value()
        == "postgresql+asyncpg://test:test@localhost:15432/test"
    )
    assert settings.valkey_url.get_secret_value() == "redis://:test@localhost:16379/0"


def test_optional_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """APP_ENV и LOG_FORMAT по умолчанию: dev и json."""
    settings = Settings(_env_file=None)
    assert settings.app_env == "dev"
    assert settings.log_format == "json"


def test_optional_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """APP_ENV=prod, LOG_FORMAT=console переопределяют дефолты."""
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("LOG_FORMAT", "console")
    settings = Settings(_env_file=None)
    assert settings.app_env == "prod"
    assert settings.log_format == "console"


def test_get_settings_cached() -> None:
    """get_settings() возвращает один и тот же экземпляр (lru_cache)."""
    first = get_settings()
    second = get_settings()
    assert first is second


def test_authz_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Дефолты authz-настроек совпадают с docker-compose (D-8)."""
    settings = Settings(_env_file=None)
    assert settings.auth_provider == "keycloak"
    assert settings.kc_url == "http://localhost:18080"
    assert settings.kc_realm == "ex-bank"
    assert settings.kc_client_id == "ex-service"
    assert settings.kc_client_secret is None


def test_authz_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """AUTH_PROVIDER/KC_* переопределяют дефолты (выбор адаптера через env)."""
    monkeypatch.setenv("AUTH_PROVIDER", "mock")
    monkeypatch.setenv("KC_URL", "http://kc.internal:8080")
    monkeypatch.setenv("KC_REALM", "test-realm")
    monkeypatch.setenv("KC_CLIENT_ID", "test-client")
    monkeypatch.setenv("KC_CLIENT_SECRET", "s3cret")
    settings = Settings(_env_file=None)
    assert settings.auth_provider == "mock"
    assert settings.kc_url == "http://kc.internal:8080"
    assert settings.kc_realm == "test-realm"
    assert settings.kc_client_id == "test-client"
    assert settings.kc_client_secret is not None
    assert settings.kc_client_secret.get_secret_value() == "s3cret"
