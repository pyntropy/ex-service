"""Общие фикстуры тестов ex-service.

Autouse-fixture выставляет обязательные переменные окружения
(EX_DB_URL, VALKEY_URL) со значениями 1-в-1 с docker-compose.yml,
чтобы тесты не падали на fail-fast конфиге (D-06, D-07).
"""

import pytest


@pytest.fixture(autouse=True)
def _default_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Выставляет дефолтные DSN/URL для всех тестов.

    Значения совпадают с docker-compose.yml (postgres 15432, valkey 16379).
    """
    monkeypatch.setenv(
        "EX_DB_URL",
        "postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service",
    )
    monkeypatch.setenv("VALKEY_URL", "redis://:valkey_dev@localhost:16379/0")
