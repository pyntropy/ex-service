# Phase 1: Фундамент ядра (логи + конфиг + БД) - Pattern Map

**Mapped:** 2026-12-09
**Files analyzed:** 8 групп файлов (config, logger, database, main.py, alembic/, baseline-миграция, .env.example, tests/)
**Analogs found:** 4 / 8 (проект greenfield — реальный код только `src/app/main.py` и `src/tests/test_health.py`)

> **Важно для planner:** кодовая база greenfield. Для config/logger/database/alembic существующих аналогов НЕТ — норматив берётся из `.planning/architecture.md`, `AGENTS.md` §12/§15 и решений D-01..D-11 в CONTEXT.md. Реальные аналоги есть только для entrypoint (`main.py`), тестов (`test_health.py`), env-файла (`.env.example`) и зависимостей (`pyproject.toml`). Все названные пути проверены через `git ls-files` — tracked source, mirror-путей нет.

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `src/app/core/config.py` (новый) | config | transform (env → typed settings) | нет аналога; конвенции импортов из `src/app/main.py` | no-analog |
| `src/app/core/logger.py` (новый) | utility (logging) | event-driven (log events) + transform (маскирование) | нет аналога | no-analog |
| `src/app/core/database.py` (новый) | service (infra core) | request-response (async DB session/pool) | нет аналога | no-analog |
| `src/app/main.py` (модификация) | entrypoint/controller | request-response | сам файл — `src/app/main.py` | exact (self) |
| `src/alembic/env.py` + `alembic.ini` (новые) | config/migration-bootstrap | batch (миграции) | нет аналога; DSN-паттерн из будущего `core/config.py` | no-analog |
| `src/alembic/versions/0001_baseline.py` (новый) | migration | batch | нет аналога | no-analog |
| `src/.env.example` (модификация) | config | transform (env defaults) | сам файл — `src/.env.example` + `docker-compose.yml` | exact (self) |
| `src/tests/test_config.py`, `test_logger.py`, `test_database.py`, обновление `test_health.py` | test | request-response / unit | `src/tests/test_health.py` | role-match |

## Pattern Assignments

### `src/app/main.py` (entrypoint, request-response) — модификация

**Analog:** сам файл `src/app/main.py` (tracked, 24 строки).

**Imports pattern** (lines 1-8): модульный docstring на русском + минимальные импорты, порядок stdlib → сторонние → `from app....`:
```python
"""Точка входа FastAPI-сервиса Ex-bank.

Сборка приложения: создание `FastAPI`, подключение маршрутов модулей
(впоследствии — через `discover_modules()`), глобальные exception handlers.
Локальный запуск: `uv run uvicorn app.main:app` (из каталога `src/`).
"""

from fastapi import FastAPI
```

**Core pattern — health endpoint** (lines 17-24): async handler, type hints на возвращаемом значении, русский docstring с разделом «Возвращает:», тег `system`:
```python
@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    """Пробный эндпоинт живости сервиса.

    Возвращает:
        dict: {"status": "ok"} — сервис жив.
    """
    return {"status": "ok"}
```

**Что переиспользовать при расширении (DB-01):**
- Сохранить путь `/api/v1/health`, тег `system`, `async def`, стиль docstring.
- Добавить проверку БД через `AsyncSession`/engine из `core/database.py` (например `SELECT 1` через `text()` — единственное допустимое место raw-выражения вне repository, т.к. это infra-health, не бизнес-запрос; либо `connection.execute(select(1))` для соблюдения «raw SQL запрещён»).
- Ответ при живой БД: `{"status": "ok", "database": "ok"}`; при недоступной — деградация статуса (решение за planner: 503 vs `{"status": "degraded"}`), формат ошибки наружу — RFC 7807 `{"error": {"code": ..., "message": ...}}` без утечки DSN/внутренностей (architecture.md §5).
- Инициализацию логгера (`core/logger.py`) и чтение конфига (`core/config.py`) делать на старте приложения; fail-fast при отсутствии обязательных env (D-06).
- Не добавлять `discover_modules()` в этой фазе — модулей ещё нет (CONTEXT.md: «Не входит»).

---

### `src/tests/*` (test) — новые + модификация `test_health.py`

**Analog:** `src/tests/test_health.py` (tracked, 12 строк).

**Полный паттерн теста** (lines 1-12): русский модульный docstring, импорт приложения от пакета `app`, `TestClient` из fastapi, синхронная тест-функция с `-> None`, docstring, assert на статус и JSON:
```python
"""Дымовой тест эндпоинта живости /api/v1/health."""

from app.main import app
from fastapi.testclient import TestClient


def test_health_returns_ok() -> None:
    """GET /api/v1/health отвечает 200 и status=ok без БД."""
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

**Что переиспользовать:**
- Структура файла: docstring → импорты (`from app....` затем сторонние — ruff isort правило `I`) → функции `test_*` с type hint `-> None` и русским docstring.
- pytest-конфиг уже есть: `testpaths = ["tests"]` (`src/pyproject.toml` lines 34-35); запуск `uv run pytest` из `src/`.
- `test_health.py` придётся обновить: текущий assert `== {"status": "ok"}` сломается после добавления поля БД в ответ — заложить это в план.
- Новые тесты: `test_config.py` (fail-fast без `EX_DB_URL`/`VALKEY_URL` — через monkeypatch env), `test_logger.py` (маскирование allowlist/denylist/regex — чистые unit-тесты процессора без I/O), `test_database.py` (создание engine/session factory; интеграция с реальным Postgres — только если доступна тестовая БД, иначе unit c mock).
- Регламент architecture.md §13: unit-тестам запрещено ходить в реальную БД; интеграционные — httpx + тестовая БД.

---

### `src/.env.example` (config) — модификация

**Analog:** сам файл `src/.env.example` (tracked, 28 строк) + `docker-compose.yml` (tracked).

**Паттерн секций** (lines 5-9): русский комментарий-заголовок секции, имена переменных совпадают с `${VAR:-default}` в compose:
```bash
# --- БД сервиса ex-service (postgres из docker-compose) ---
EX_DB_NAME=ex_service
EX_DB_USER=ex_service
EX_DB_PASSWORD=ex_service_dev
EX_DB_PORT=15432
```

**Целевые переменные приложения** (lines 24-28) — сейчас закомментированы, фаза 1 их активирует:
```bash
# --- Приложение (целевые, появятся с core/config.py) ---
# DATABASE_URL=postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service
# VALKEY_URL=redis://:valkey_dev@localhost:16379/0
# KC_URL=http://localhost:18080
# KC_REALM=ex-bank
```

**Compose-дефолты для сверки** (`docker-compose.yml` lines 15-19): `POSTGRES_DB: ${EX_DB_NAME:-ex_service}`, `POSTGRES_USER: ${EX_DB_USER:-ex_service}`, `POSTGRES_PASSWORD: ${EX_DB_PASSWORD:-ex_service_dev}`, порт `${EX_DB_PORT:-15432}:5432`; valkey: `${VALKEY_PASSWORD:-valkey_dev}`, `${VALKEY_PORT:-16379}:6379` (lines 86-88).

**Что переиспользовать / изменить:**
- Раскомментировать блок «Приложение», но привести имена к решениям D-06/D-07: обязательные `EX_DB_URL` (вместо `DATABASE_URL`!) и `VALKEY_URL`. DSN: `postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service`.
- Добавить `LOG_FORMAT` (D-01: переключение stdout/file dev-режима) и переменную окружения режима (dev/prod) — точные имена на усмотрение агента, но задокументировать в `.env.example`.
- Сохранить стиль: русские комментарии-секции, дефолты 1-в-1 с compose.

---

### `src/app/core/config.py` (config, transform) — новый, аналога нет

**Норматив вместо аналога:** CONTEXT.md D-06/D-07 + CONVENTIONS.md («Конфиг — через pydantic-settings, без чтения `os.environ` в бизнес-коде»).

**Единственный реальный образец стиля** — imports/docstring из `src/app/main.py` lines 1-8 (см. выше): русский модульный docstring, порядок импортов stdlib → сторонние (`pydantic_settings`) → локальные.

**Ориентир формы (из RESEARCH/стека, не из кодовой базы):** класс `Settings(BaseSettings)` с `model_config = SettingsConfigDict(env_file=".env", ...)`, обязательные поля `ex_db_url`/`valkey_url` без дефолтов (fail-fast = ValidationError при старте), опциональные `log_format` и пр. Экземпляр создаётся один раз на старте; DI дальше через параметры, не глобальный синглтон в бизнес-коде (architecture.md §15). Зависимость `pydantic-settings>=2.6` уже в `src/pyproject.toml` line 12.

---

### `src/app/core/logger.py` (utility/logging, event-driven + transform) — новый, аналога нет

**Норматив вместо аналога:** CONTEXT.md D-01..D-05 + AGENTS.md §12 (маскирование ПДн обязательно).

**Ключевые требования к структуре (из решений, копировать нечего — писать с нуля):**
- structlog (зависимость `structlog>=26.1.0` уже в `pyproject.toml` line 14), JSON в stdout; в dev — дубль в файл (D-01, переключение через env `LOG_FORMAT`).
- Request-id middleware: заголовок `X-Request-ID` или UUID → contextvar → structlog processor (D-02). Middleware живёт рядом с логгером/в main.py, привязка через `structlog.contextvars`.
- Процессор маскирования: allowlist полей `fio, full_name, passport, passport_serial, passport_number, account, account_number, inn, ogrnip, kpp, phone, email, birth_date, snils` → `***` (D-03); denylist `password, secret, token, api_key, dsn, authorization` → `***` (D-04); regex-fallback по значениям: телефон `+7…`, паспорт `\d{4}\s?\d{6}`, СНИЛС `\d{3}-\d{3}-\d{3} \d{2}`, ИНН 10/12 цифр, счета/карты 16–20 цифр (D-05).
- Стиль: русский docstring к каждой функции (CONVENTIONS.md), type hints, ruff E/F/I/UP/B, line-length 100.

---

### `src/app/core/database.py` (service/infra, request-response) — новый, аналога нет

**Норматив вместо аналога:** architecture.md (AsyncSession, connection pool; SQLAlchemy 2.0 async, asyncpg) + STACK.md.

**Ориентиры:** зависимости `sqlalchemy[asyncio]>=2.0`, `asyncpg>=0.30` уже в `pyproject.toml` lines 8-9. Форма: `create_async_engine(settings.ex_db_url, pool_...)` + `async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)`; фабрики создаются из конфига, отдаются через DI/Depends — без глобальных синглтонов в бизнес-коде. Код переносим между SQLite и Postgres (generic-типы, без диалект-специфики) — CONVENTIONS.md. UoW в этой фазе НЕ делать (следующие микрофазы).

---

### `src/alembic/` (migration-bootstrap + migration, batch) — новые, аналога нет

**Норматив вместо аналога:** CONTEXT.md D-08..D-11; зависимость `alembic>=1.14` в `pyproject.toml` line 10.

**Требования:**
- `uv run alembic init alembic` из `src/`; `env.py` читает DSN из `app.core.config` (НЕ из `alembic.ini`) — единый источник конфига (D-10). Async-вариант env.py (`run_async_migrations` через `async_engine_from_config`/engine из core) согласуется с async-first; либо sync-DSN `postgresql://` для миграций — решение planner.
- Baseline `versions/0001_baseline.py`: пустая схема, только `alembic_version` создаётся самим alembic (D-08); upgrade/downgrade — pass/no-op.
- Применение отдельно: `uv run alembic upgrade head` перед стартом сервиса, не в lifespan приложения (D-09).
- `script_location` в `alembic.ini` указывает на `alembic/`; sqlalchemy.url оставить пустым/заглушкой с комментарием, что URL берётся из config.

## Shared Patterns

### Русский docstring + type hints (все новые файлы)
**Source:** `src/app/main.py` lines 17-24, `src/tests/test_health.py` lines 7-8
**Apply to:** config.py, logger.py, database.py, alembic/env.py, все тесты
```python
async def health() -> dict[str, str]:
    """Пробный эндпоинт живости сервиса.

    Возвращает:
        dict: {"status": "ok"} — сервис жив.
    """
```

### Порядок импортов (ruff isort, правило `I`)
**Source:** `src/tests/test_health.py` lines 3-4; CONVENTIONS.md §Import Organization
**Apply to:** все новые .py файлы
```python
from app.main import app          # локальные from app.... — после сторонних по isort-группам
from fastapi.testclient import TestClient
```
Порядок групп: stdlib → сторонние (`fastapi`, `sqlalchemy`, `pydantic_settings`, `structlog`) → `from app....`. Path aliases не используются; все uv-команды из `src/`.

### Tooling-гейт (обязателен перед завершением задачи)
**Source:** `src/pyproject.toml` lines 26-35
**Apply to:** все новые/изменённые файлы
```toml
[tool.ruff]
line-length = 100
target-version = "py312"
src = ["app", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B"]

[tool.pytest.ini_options]
testpaths = ["tests"]
```
Команды из `src/`: `uv run ruff check app tests`, `uv run ruff format app tests`, `uv run pytest`.

### Fail-fast конфигурация и отсутствие секретов в логах
**Source:** CONTEXT.md D-04/D-06 (норматив, кода нет)
**Apply to:** config.py, logger.py, database.py, alembic/env.py
- Обязательные `EX_DB_URL`, `VALKEY_URL` без дефолтов → падение на старте при отсутствии.
- Поле `dsn` в denylist маскирования — DSN никогда не попадает в логи открытым (logger.py), в ошибках health наружу тоже не светить внутренности (architecture.md §5).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `src/app/core/config.py` | config | transform | Greenfield: `core/` ещё не существует; норматив — D-06/D-07 + pydantic-settings из стека |
| `src/app/core/logger.py` | utility (logging) | event-driven/transform | Логгера в коде нет; норматив — D-01..D-05 + AGENTS.md §12 |
| `src/app/core/database.py` | service (infra) | request-response | БД-слоя в коде нет; норматив — architecture.md (SQLAlchemy 2.0 async) |
| `src/alembic/env.py`, `alembic.ini` | config/migration | batch | Миграций нет; генерируется `alembic init`, DSN из core/config.py (D-10) |
| `src/alembic/versions/0001_baseline.py` | migration | batch | Первая миграция в проекте; пустой baseline (D-08, D-11) |

Для этих файлов planner использует норматив `.planning/architecture.md` + решения CONTEXT.md; примеры кода выше даны как ориентиры формы, а не как копируемый код.

## Metadata

**Analog search scope:** `src/**/*.py` (glob — всего 2 файла: `app/main.py`, `tests/test_health.py`), `src/pyproject.toml`, `src/.env.example`, `docker-compose.yml`
**Files scanned:** 5 tracked-файлов кода/конфига + 4 нормативных документа (.planning/*)
**Tracked-source gate:** все analog-пути подтверждены `git ls-files` (non-empty); gitignored mirror-путей нет
**Pattern extraction date:** 2026-12-09