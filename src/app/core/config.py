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

    # Логирование health-эндпоинта (GET /api/v1/health). По умолчанию False:
    # запросы к живости (мониторинг, k8s-пробы) не пишутся в логи, чтобы не засорять.
    health_check: bool = False

    # Аутентификация (модуль authz): выбор провайдера учёток и Keycloak (D-8).
    # Дефолты совпадают с docker-compose.yml (Keycloak на хост-порту 18080).
    auth_provider: Literal["keycloak", "mock"] = "keycloak"
    kc_url: str = "http://localhost:18080"
    kc_realm: str = "ex-bank"
    kc_client_id: str = "ex-service"
    kc_client_secret: SecretStr | None = None

    # Pre-auth (модуль pre_auth): Fernet-ключ шифрования ПДн в кеше (Q11).
    # Формат: base64-urlsafe 32 байта (Fernet.generate_key()).
    # Dev-дефолт — фиксированный ключ из .env.example; в prod обязателен свой.
    pre_auth_encryption_key: SecretStr = SecretStr("4mpjgHJJCMKdLCMLK9Ypbx81fPWNLi7qf5Wz-xlM8LU=")

    # Email-провайдер (OTP email-канал): mock — лог кода в Loki (дефолт);
    # smtp — боевая отправка через SMTP (поля ниже нужны только для smtp).
    email_provider: Literal["mock", "smtp"] = "mock"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr | None = None
    smtp_from: str = ""
    smtp_use_tls: bool = True
    smtp_starttls: bool = False

    # Rate-limit (модуль rate_limit): HMAC-ключ для идентификаторов email/phone.
    # В prod обязателен (RATE_LIMIT_HMAC_KEY): идентификаторы не читаемы в Valkey.
    # Без ключа (dev) — fail-open: открытый email/phone в ключах счётчиков.
    rate_limit_hmac_key: SecretStr | None = None

    # Outbox-воркер (фоновая публикация доменных событий): период выборки
    # unpublish-нутых событий (сек). Broker — Valkey (valkey_url).
    outbox_worker_interval: int = 5


@functools.lru_cache
def get_settings() -> Settings:
    """Единственный accessor настроек приложения.

    Возвращает:
        Settings: закэшированный экземпляр настроек (lru_cache).
    """
    return Settings()
