---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Codebase Structure

**Analysis Date:** 2026-12-09

## Статус

Greenfield: код — только каркас (`src/app/main.py`, `src/tests/test_health.py`). Целевая структура — единственная нормативная копия в `instructions/architecture.md`; раздел «Where to Add New Code» описывает, куда класть новый код.

## Directory Layout

```
ex-service/
├── AGENTS.md                     # Главный документ агента + команды
├── opencode.json                 # Конфиг OpenCode (инструкции агентам)
├── docker-compose.yml            # Локальная инфраструктура (postgres, keycloak, valkey)
├── instructions/                 # Инструкции агента (эти документы + норматив)
│   ├── architecture.md           # Единый норматив: регламент + целевая структура
│   └── *.md                      # Карта реального состояния кода
├── .opencode/
│   └── agents/
│       └── ex-service-expert.md  # Subagent-эксперт по репозиторию
└── src/                          # Корень Python-проекта (uv, Python >=3.12)
    ├── pyproject.toml            # Зависимости, ruff, pytest, hatchling
    ├── uv.lock                   # Lockfile
    ├── .env.example              # Шаблон переменных окружения
    ├── app/
    │   └── main.py               # Точка входа FastAPI (пока только /api/v1/health)
    └── tests/
        └── test_health.py        # Дымовой тест health-эндпоинта
```

## Целевая структура проекта

Целевая структура `src/` (норматив) — единственная, в `instructions/architecture.md`, раздел «Часть 1: Целевая структура проекта». Здесь она не дублируется: при расхождении реального кода с нормативом правится код или норматив, а не этот файл.

## Directory Purposes

**`instructions/architecture.md`:**
- Purpose: единый норматив — архитектурный регламент (слои, UoW, Result, границы модулей) + целевая структура проекта.
- Подключён как инструкция агента через `opencode.json`.

**`src/`:**
- Purpose: корень Python-проекта (uv): импортируемый пакет `app/` + тулинг.
- Contains: код (`app/`), тесты (`tests/`), `pyproject.toml`, `uv.lock`, `.env.example`, `.venv/`.
- Все `uv`-команды выполняются из `src/`.

**`.opencode/`:**
- Purpose: конфигурация агентов OpenCode.
- Contains: `agents/ex-service-expert.md` (subagent-эксперт по репо).

**`instructions/`:**
- Purpose: инструкции агента (подключены в `opencode.json`).
- Contains: `architecture.md` (норматив), `codebase-architecture.md`, `STRUCTURE.md`, `CONVENTIONS.md`, `STACK.md`, `TESTING.md`, `INTEGRATIONS.md`, `CONCERNS.md` (карта состояния кодовой базы).

## Key File Locations

**Entry Points:**
- `src/app/main.py`: точка входа FastAPI (`app.main:app`), запуск `uv run uvicorn app.main:app` из `src/`.
- `docker-compose.yml`: локальная инфраструктура — postgres 17 (порт 15432), postgres 17 + Keycloak (18080), valkey 8 (16379), valkey-admin (18081).

**Configuration:**
- `src/pyproject.toml`: зависимости (fastapi, sqlalchemy[asyncio], asyncpg, alembic, pydantic, pydantic-settings, uvicorn), ruff (line-length 100, py312, select E/F/I/UP/B), pytest (testpaths = tests).
- `src/.env.example`: шаблон env (существует; значения не читать в артефактах).
- `opencode.json`: инструкции агентов (`AGENTS.md`, `instructions/architecture.md`).
- `AGENTS.md`: команды разработки, неизменные принципы, архитектурный регламент.

**Core Logic (цель):**
- Целевой код: `src/app/core/`, `src/app/shared/`, `src/app/infrastructure/`, `src/app/modules/<name>/` (норматив: `instructions/architecture.md`).

**Testing:**
- `src/tests/test_health.py`: единственный тест (дымовой, FastAPI TestClient).

## Naming Conventions

**Files:**
- Python: snake_case — `main.py`, `test_health.py`, `use_cases/<verb>_<noun>.py` (норматив: `verify_authority.py`, `sign_document.py`).
- Документация/спеки: kebab-case — `architecture.md`, `instructions/*.md`.

**Directories:**
- Модули — lowercase без подчёркиваний: `identity`, `kyc`, `documents`, `communications`, `tasks`, `accounts`, `credits`, `trade_finance`, `audit`.
- Файлы внутри модуля: `router.py`, `schemas.py`, `models.py`, `repository.py`, `public_api.py`, `use_cases/`, `queries/`, `event_handlers.py`, `ports.py`, `README.md`.

**Classes / Functions:**
- Классы PascalCase: `<Verb><Noun>UseCase`; функции/переменные snake_case; type hints обязательны на публичных функциях.
- События: `<Entity><PastTenseVerb>Event` (`DocumentSignedEvent`).
- Контракты: `<Module>PublicApiProtocol`.

**Docstrings/comments:** на русском (что делает, параметры, возврат, побочные эффекты); имена сущностей — в терминологии `instructions/architecture.md`.

## Where to Add New Code

**Новый модуль (bounded context):**
1. Создать `src/app/modules/<name>/`: `router.py`, `schemas.py`, `models.py`, `repository.py`, `public_api.py`, `README.md` (+ `event_handlers.py`, если слушает события).
2. В `public_api.py` определить `<Module>PublicApiProtocol`, зарегистрировать в `module_registry`.
3. Добавить forbidden-контракт в `.importlinter` + имя модуля в `source_modules` других контрактов.
4. `main.py` не править — `discover_modules()` подхватит автоматически.

**Новый endpoint:**
- Implementation: `src/app/modules/<name>/router.py` (роутер с тегом и явным `response_model`, монтируется под `/api/v1`).
- Схемы запроса/ответа: `src/app/modules/<name>/schemas.py`.

**Новый сценарий/бизнес-операция:**
- Implementation: `src/app/modules/<name>/use_cases/<verb>_<noun>.py` — класс `<Verb><Noun>UseCase` с `execute()`.
- Read-only выборка: `src/app/modules/<name>/queries/<name>.py`.

**Новое доменное событие:**
- Контракт: `src/app/shared/events.py` (frozen dataclass) — publishing модуль и listener'ы обязаны ссылаться только на него.

**Внешняя интеграция:**
- Порт: `src/app/core/ports.py` (общий) или `src/app/modules/<name>/ports.py` (специфичный).
- Адаптер: `src/app/infrastructure/<area>/<name>_adapter.py` — обязательны боевой и mock; выбор через env-конфиг.

**Utilities:**
- Сквозные механизмы: `src/app/core/` (кроме доменной логики); синхронные DTO-контракты: `src/app/shared/dto.py`.

**Миграции:**
- Alembic: `src/alembic/` (внутри корня Python-проекта, норматив: `instructions/architecture.md`).

**Tests:**
- Unit (UseCase + FakeUoW + FakePublicApi, без БД): `tests/unit/`.
- Integration (API через httpx + тестовая БД): `tests/integration/`.
- Границы модулей: `tests/test_architecture.py`.
- Сейчас тесты лежат плоско в `src/tests/` (`test_health.py`).

## Special Directories

**`src/.venv/`:**
- Purpose: виртуальное окружение uv (устанавливается `uv sync --group dev`).
- Generated: Yes; Committed: No (`.gitignore`).

**`src/__pycache__/`, `src/.pytest_cache/`, `src/.ruff_cache/`:**
- Purpose: артефакты Python/pytest/ruff.
- Generated: Yes; Committed: No (`.gitignore`).

**`src/.env.example`:**
- Purpose: шаблон переменных окружения (дефолты совпадают с `docker-compose.yml`).
- Committed: Yes; `.env` — gitignore-аемый, содержит реальные секреты.

**`instructions/`:**
- Purpose: инструкции агента OpenCode; Committed: Yes.

---

*Structure analysis: 2026-12-09*
