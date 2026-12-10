"""Конфигурация сервиса Ex-bank (pydantic-settings).

Единый источник настроек приложения: обязательные переменные окружения
читаются из env (EX_DB_URL, VALKEY_URL), fail-fast при старте без них.
DSN для миграций (alembic env.py) берётся отсюда же — единственный
источник конфига (D-10).
"""

import functools
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки сервиса, загружаемые из переменных окружения.

    Обязательные поля объявлены без дефолтов — pydantic-settings
    пробросит ValidationError при их отсутствии (fail-fast, D-06).
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Обязательные (без дефолтов): DSN Postgres и URL Valkey.
    ex_db_url: SecretStr
    valkey_url: SecretStr

    # Опциональные с дефолтами: окружение и формат логов (D-01, D-07).
    app_env: Literal["dev", "prod"] = "dev"
    log_format: Literal["json", "console"] = "json"


@functools.lru_cache
def get_settings() -> Settings:
    """Единственный accessor настроек приложения.

    Возвращает:
        Settings: закэшированный экземпляр настроек (lru_cache).
    """
    return Settings()
