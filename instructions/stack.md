---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Technology Stack

**Analysis Date:** 2026-12-09

> Статус: greenfield — есть только каркас приложения (`src/app/main.py` с health-эндпоинтом) и локальная инфраструктура (`docker-compose.yml`). Целевой стек зафиксирован в `src/pyproject.toml`, `AGENTS.md` и `instructions/architecture.md`.

## Languages

**Primary:**
- Python 3.12 (`requires-python = ">=3.12"` в `src/pyproject.toml`; фактический интерпретатор uv-менеджента — CPython 3.12.12, `src/.venv/pyvenv.cfg`) — весь backend ex-service

**Secondary:**
- Not detected (frontend — отдельный Vue-проект, вне scope репозитория)

## Runtime

**Environment:**
- CPython 3.12 (uv-менеджмент: `uv run uvicorn app.main:app` из каталога `src/`)
- Корень Python-проекта — `src/` (uv workdir), импорты вида `from app....`

**Package Manager:**
- uv (venv в `src/.venv/`)
- Lockfile: present — `src/uv.lock`

## Frameworks

**Core:**
- FastAPI 0.166.0 (`fastapi>=0.115` в `src/pyproject.toml`) — HTTP-фреймворк; точка входа `src/app/main.py`
- SQLAlchemy 2.1.10 (`sqlalchemy[asyncio]>=2.0`) — ORM, только async (asyncpg), запросы в repository-слое
- Pydantic 2.14.4 — схемы запросов/ответов (валидация входа/выхода)
- Pydantic-settings 2.16.4 — конфиг через env (без `os.environ` в бизнес-коде)
- Alembic 1.20.1 (`alembic>=1.14`) — миграции PostgreSQL
- Uvicorn 0.56.0 (`uvicorn[standard]>=0.34`) — ASGI-сервер (`app.main:app`)

**Testing:**
- pytest 9.2.0 (`pytest>=8.3`, группа `dev`) — конфиг в `src/pyproject.toml` (`testpaths = ["tests"]`)
- httpx 0.29.0 — TestClient FastAPI (`src/tests/test_health.py`)

**Build/Dev:**
- hatchling — build-backend (`[build-system]` в `src/pyproject.toml`, wheel-таргет `packages = ["app"]`)
- ruff 0.17.6 — линт и форматирование: `uv run ruff check app tests` / `uv run ruff format app tests`; правила `E, F, I, UP, B`, line-length 100, target py312 (`[tool.ruff]` в `src/pyproject.toml`)
- ty (планируется) — статическая проверка типов (type checker), добавлен в `dev`-зависимости

## Key Dependencies

**Critical:**
- fastapi — HTTP-слой (роутеры `/api/v1`)
- sqlalchemy[asyncio] + asyncpg — доступ к данным (ORM 2.0, async-драйвер Postgres)
- alembic — схема БД
- pydantic / pydantic-settings — DTO и конфиг

**Infrastructure:**
- uvicorn[standard] — запуск ASGI-приложения
- anyio 4.16.0 / starlette 1.10.0 / greenlet 3.5.6 — транзитивные зависимости FastAPI/SQLAlchemy (в `src/uv.lock`)

**Запланированные (в зависимостях пока отсутствуют):**
- Celery (брокер — Valkey/Redis; см. `docker-compose.yml`) — фоновые задачи
- КриптоПро (УКЭП), S3/MinIO, Kafka — внешние интеграции (см. `integrations.md`), адаптеры будут в `src/app/infrastructure/` по `instructions/architecture.md`

## Configuration

**Environment:**
- Переменные — через `pydantic-settings`, целевой файл `src/app/core/config.py` (по `instructions/architecture.md`)
- Пример: `src/.env.example` (копируется в `src/.env`, который gitignore-ится по `.gitignore`)
- Ключевые переменные: `EX_DB_URL`, `VALKEY_URL`, `KC_ISSUER`, `KC_CLIENT_ID`, `KC_CLIENT_SECRET` (значения по умолчанию совпадают с `docker-compose.yml`)
- Код должен быть переносим между SQLite и Postgres (generic-типы SQLAlchemy, `instructions/architecture.md`)

**Build:**
- `src/pyproject.toml` — метаданные проекта, зависимости, ruff/pytest-конфиг, hatchling-build
- `src/uv.lock` — зафиксированные версии

## Platform Requirements

**Development:**
- Python 3.12 + uv (`uv sync --group dev` из `src/`)
- Docker Compose (`docker compose up -d` из корня репозитория): postgres 17 (хост-порт 15432), postgres 17 + Keycloak (18080), valkey 8 (16379) + valkey-admin (18081) — см. `docker-compose.yml`
- Команды: `uv run uvicorn app.main:app`, `uv run pytest`, `uv run ruff check app tests` (все из `src/`)

**Production:**
- Deployment target и CI не определены (greenfield; `AGENTS.md`: «CI пока нет», «боевое окружение с первого коммита» — реальная БД, автодеплой)
- БД: Postgres 17 (asyncpg, host-порт 15432 локально)
- Кэш/брокер: Valkey 8 (Redis-совместимый, порт 16379)
- IdP: Keycloak (порт 18080, realm `ex-bank`)

---

*Stack analysis: 2026-12-09*
