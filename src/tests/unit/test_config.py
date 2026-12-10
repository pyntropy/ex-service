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
