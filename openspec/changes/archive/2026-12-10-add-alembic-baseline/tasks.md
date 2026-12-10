# Tasks

## 1. Конфигурация (core/config.py)

- [x] 1.1 Создать `src/app/core/config.py`: `Settings(BaseSettings)` с `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")`; обязательные поля `ex_db_url: str`, `valkey_url: str` (без дефолтов); опциональные `app_env: Literal["dev", "prod"] = "dev"`, `log_format: Literal["json", "console"] = "json"`; `get_settings() -> Settings` с `functools.lru_cache`. Проверка: `python -m py_compile src/app/core/config.py`; `grep -c 'class Settings' src/app/core/config.py` = 1.
- [x] 1.2 Создать `src/tests/conftest.py`: autouse-fixture (monkeypatch) выставляет `EX_DB_URL=postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service` и `VALKEY_URL=redis://:valkey_dev@localhost:16379/0`. Создать пустые `src/tests/unit/__init__.py` и `src/tests/integration/__init__.py`. Проверка: `cd src && uv run pytest tests/unit/test_config.py -q` — все passed (>= 5 тестов: два отсутствующих env, каждый по отдельности, успех, env-переключение, lru_cache).
- [x] 1.3 Создать `src/tests/unit/test_config.py`: тесты fail-fast (ValidationError без EX_DB_URL/VALKEY_URL), успешная загрузка с env, опциональные поля с дефолтами, lru_cache. `Settings(_env_file=None)` для изоляции от локального `.env`. Без TestClient/create_engine (unit без БД/HTTP). Проверка: `cd src && uv run pytest tests/unit/test_config.py -q` — все passed.

## 2. Инициализация Alembic (файлы)

- [x] 2.1 Создать `src/alembic.ini`: `script_location = alembic`; `sqlalchemy.url` пустой с русским комментарием «DSN берётся из app.core.config (D-10)»; секции логирования не печатают DSN. Проверка: `grep -c 'script_location' src/alembic.ini` = 1; в ini нет `postgresql://`.
- [x] 2.2 Создать `src/alembic/env.py` (async-вариант): `from app.core.config import get_settings`; `create_async_engine(get_settings().ex_db_url, poolclass=pool.NullPool)`; `run_async_migrations` через `connection.run_sync(do_run_migrations)`; offline-режим с тем же url; `target_metadata = None`; русские docstring, type hints. Проверка: `grep -c 'get_settings' src/alembic/env.py` >= 1; `python -m py_compile src/alembic/env.py`.
- [x] 2.3 Создать `src/alembic/script.py.mako` (шаблон alembic init) и `src/alembic/versions/0001_baseline.py`: `revision = "0001"`, `down_revision = None`, `branch_labels = None`, `depends_on = None`; `upgrade()`/`downgrade()` — `pass` с русским docstring (пустая схема, `alembic_version` создаёт alembic, D-08). Имя файла строго `0001_baseline.py` (D-11). Проверка: файлы существуют; `python -m py_compile src/alembic/versions/0001_baseline.py`.

## 3. Unit-тесты baseline (без БД)

- [x] 3.1 Создать `src/tests/unit/test_baseline.py`: загрузка модуля миграции через `importlib.util.spec_from_file_location` (путь от `Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0001_baseline.py"`); тесты: revision == "0001", down_revision is None, upgrade()/downgrade() no-op без аргументов, имя файла. Без create_engine/connect/psql (архитектура §13). Проверка: `cd src && uv run pytest tests/unit/test_baseline.py -q` — все passed (>= 3 теста).

## 4. Live-проверка на БД

- [x] 4.1 Поднять инфраструктуру `docker compose up -d`; precondition: `docker exec ex-postgres pg_isready -U ex_service -d ex_service` → "accepting connections". Проверка: команда exit 0.
- [x] 4.2 Применить baseline: `cd src && uv run alembic upgrade head` → exit 0, вывод содержит "Running upgrade  -> 0001"; `uv run alembic current` → "0001 (head)". Проверка: `docker exec ex-postgres psql -U ex_service -d ex_service -tAc "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'"` = 1 (только `alembic_version`, D-08).
- [x] 4.3 Идемпотентность: повторный `uv run alembic upgrade head` на применённой схеме → exit 0 без "Running upgrade". Round-trip: `uv run alembic downgrade base` → `uv run alembic upgrade head` → `uv run alembic current` → "0001 (head)". Проверка: все команды exit 0.

## 5. Проверка качества

- [x] 5.1 `cd src && uv run ruff check app tests && uv run ruff format --check app tests` — чисто. `cd src && uv run pytest -q` — весь набор passed. Проверка: exit 0, нет "failed"/"error".

## Workflow follow-up

- Зафиксировать в SUMMARY расхождение ini placement (src/alembic.ini vs дерево architecture.md) — приоритет залоченной команды D-09 (см. design.md, Decision 1).
- После архивации: `openspec archive add-alembic-baseline` обновит `openspec/specs/database/migrations/spec.md` и `openspec/specs/core/config/spec.md`.
- Отложенные GSD-планы (01-01 health/database/logger, 01-02 маскирование, 01-04 request-id) — не в scope этого change; могут вернуться отдельными OpenSpec changes.