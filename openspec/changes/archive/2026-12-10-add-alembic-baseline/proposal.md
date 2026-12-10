# Proposal

## Why

Схема БД ex-service должна версионироваться с самого начала (принцип AGENTS.md: боевое окружение с первого коммита). Alembic уже в зависимостях (`src/pyproject.toml`, `alembic>=1.14`), но каталога `src/alembic/` нет — миграции сейчас применить нечем. Требуется минимум: инициализация Alembic + baseline-миграция, чтобы таблицы будущих модулей (identity, kyc, documents…) мигрировались по мере появления.

## What Changes

- Минимальный `src/app/core/config.py`: `Settings(BaseSettings)` с обязательными полями `ex_db_url`, `valkey_url` (без дефолтов — fail-fast, D-06/CFG-01/CFG-02), `get_settings()` с `lru_cache` — единый accessor конфига (D-10). Без hardcoded DSN/паролей.
- Инициализация Alembic: `src/alembic.ini` (скрипты в `src/alembic/`, `sqlalchemy.url` пустой — DSN берётся из `app.core.config`) + `src/alembic/env.py` (async-окружение, DSN из единого источника конфига, offline-режим).
- Baseline-миграция `src/alembic/versions/0001_baseline.py`: `revision = "0001"`, `down_revision = None`, upgrade/downgrade — no-op; таблица приложения не создаётся, `alembic_version` создаётся самим Alembic.
- Unit-тесты структуры baseline (`src/tests/unit/test_baseline.py`) — без БД.
- Миграции применяются **отдельной командой** `uv run alembic upgrade head` из `src/` перед стартом сервиса; в lifespan приложения миграции не встраиваются.

## Capabilities

### New Capabilities

- `database/migrations`: жизненный цикл схемы БД — инициализация Alembic, baseline-миграция, единый источник DSN из конфига, идемпотентное применение и round-trip upgrade/downgrade.
- `core/config`: загрузка конфигурации из env через pydantic-settings — обязательные поля без дефолтов, fail-fast на старте, единый accessor `get_settings()` для всего приложения (включая env.py миграций).

### Modified Capabilities

Нет — спецификаций в проекте ещё нет (`openspec/specs/` пуст).

## Impact

- Новые файлы: `src/app/core/config.py`, `src/alembic.ini`, `src/alembic/env.py`, `src/alembic/script.py.mako`, `src/alembic/versions/0001_baseline.py`, `src/tests/unit/test_baseline.py`, `src/tests/unit/test_config.py`, `src/tests/conftest.py`, `src/tests/unit/__init__.py`, `src/tests/integration/__init__.py`.
- Зависимости: новых нет — `alembic>=1.14`, `pydantic-settings>=2.6` уже в `src/pyproject.toml`/`uv.lock`.
- Конфиг: `env.py` импортирует `get_settings()` из `app.core.config` — `config.py` создаётся в рамках этого же change.
- БД: после применения в схеме `public` появится ровно одна таблица `alembic_version`.
- Инфраструктура: для live-проверки нужен поднятый `docker compose` (postgres 15432).

**Out of scope:** таблицы бизнес-модулей (появятся в фазах модулей), автоприменение миграций при старте приложения, health-эндпоинт с проверкой БД (DB-01), `core/database.py` (engine/session-фабрики), маскирование ПДн в логах (LOG-02), request-id middleware и логирование (LOG-01/LOG-03 — GSD-планы 01-01/01-02/01-04, остаются на потом).