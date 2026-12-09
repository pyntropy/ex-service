---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Codebase Structure

**Analysis Date:** 2026-12-09

## Статус

Greenfield: код — только каркас (`src/app/main.py`, `src/tests/test_health.py`). Целевая структура зафиксирована в `.planning/architecture.md` и `AGENTS.md`; раздел «Where to Add New Code» описывает, куда класть новый код.

## Directory Layout

```
ex-service/
├── AGENTS.md                     # Главный архитектурный регламент + команды
├── opencode.json                 # Конфиг OpenCode (инструкции агентам)
├── docker-compose.yml            # Локальная инфраструктура (postgres, keycloak, valkey)
├── .planning/                    # Артефакты GSD (PROJECT.md, ROADMAP.md, codebase/)
├── .opencode/
│   └── agents/
│       └── ex-service-expert.md  # Subagent-эксперт по репозиторию
├── .planning/                    # Артефакты GSD (codebase map, architecture, planning)
│   ├── project-description.md    # Домен, сущности, scope, интеграции
│   ├── architecture.md     # Правила кода и слои
│   ├── project-structure.md      # Целевая структура src/
│   └── documentation-map.md      # Карта документации
└── src/                          # Корень Python-проекта (uv, Python >=3.12)
    ├── pyproject.toml            # Зависимости, ruff, pytest, hatchling
    ├── uv.lock                   # Lockfile
    ├── .env.example              # Шаблон переменных окружения
    ├── app/
    │   └── main.py               # Точка входа FastAPI (пока только /api/v1/health)
    └── tests/
        └── test_health.py        # Дымовой тест health-эндпоинта
```

## Целевая структура `src/` (норматив, по `.planning/architecture.md`)

```
src/
├── main.py*                      # Сборка FastAPI, discover_modules(), DI
├── core/                         # Ядро фреймворка
│   ├── config.py                 # pydantic-settings, всё из env
│   ├── database.py               # AsyncSession, engine
│   ├── middleware.py
│   ├── uow.py                    # Unit of Work + накопление событий
│   ├── event_bus.py              # Публикация строго после uow.commit()
│   ├── ports.py                  # Общие порты (FileStoragePort, MessageBrokerPort)
│   ├── logger.py                 # structlog + маскирование ПДн
│   ├── security.py               # JWT, Depends(get_current_user)
│   ├── exceptions.py             # RFC 7807
│   ├── result.py                 # Result[T, DomainError]
│   └── registry.py               # ModuleRegistry
├── infrastructure/               # Адаптеры портов (боевой + mock)
│   ├── storage/{s3_adapter.py, local_adapter.py}
│   ├── brokers/{kafka_adapter.py, memory_adapter.py}
│   ├── crypto/{cryptopro_adapter.py, mock_adapter.py}
│   └── abs_bank/mock_abs_adapter.py
├── shared/                       # Единственная точка пересечения модулей
│   ├── events.py                 # frozen dataclass события
│   └── dto.py                    # DTO синхронных вызовов
└── modules/                      # Вертикальные bounded contexts
    ├── identity/                 # router, schemas, models, repository (private),
    │   ├── router.py             # public_api (+ Protocol), event_handlers (private),
    │   ├── schemas.py            # use_cases/ (1 файл = 1 действие),
    │   ├── models.py             # queries/ (read-only), README.md
    │   ├── repository.py
    │   ├── public_api.py
    │   ├── event_handlers.py
    │   ├── use_cases/
    │   └── README.md
    ├── kyc/                      # + validator.py (JSON Schema)
    ├── documents/                # + consumers.py (статусы из АБС),
    ├── communications/           #   ports.py (SignatureVerifierPort),
    ├── tasks/                    #   queries/get_calendar_events.py
    ├── accounts/                 #   ports.py (AbsAccountPort)
    ├── credits/
    ├── trade_finance/
    └── audit/                    # audit_logs (append-only), слушает все события
```

Также нормативно (корень репозитория): `.importlinter` (контракты границ), `alembic/` (миграции), `tests/unit/`, `tests/integration/`, `tests/test_architecture.py`.

## Directory Purposes

**`.planning/architecture.md`:**
- Purpose: корневые спеки — источник истины по поведению системы (сущности, процессы, API, конвенции).
- Contains: Markdown-спеки; файлы подключены как инструкции агентов через `opencode.json`.
- Key files: `project-description.md`, `architecture.md`, `project-structure.md`.

**`src/`:**
- Purpose: корень Python-проекта (uv): импортируемый пакет `app/` + тулинг.
- Contains: код (`app/`), тесты (`tests/`), `pyproject.toml`, `uv.lock`, `.env.example`, `.venv/`.
- Все `uv`-команды выполняются из `src/`.

**`.opencode/`:**
- Purpose: конфигурация агентов OpenCode.
- Contains: `agents/ex-service-expert.md` (subagent-эксперт по репо).

**`.planning/`:**
- Purpose: артефакты GSD (plan/execute workflow).
- Contains: `codebase/` (эти документы), PROJECT.md, ROADMAP.md, STATE.md, фазы.

## Key File Locations

**Entry Points:**
- `src/app/main.py`: точка входа FastAPI (`app.main:app`), запуск `uv run uvicorn app.main:app` из `src/`.
- `docker-compose.yml`: локальная инфраструктура — postgres 17 (порт 15432), postgres 17 + Keycloak (18080), valkey 8 (16379), valkey-admin (18081).

**Configuration:**
- `src/pyproject.toml`: зависимости (fastapi, sqlalchemy[asyncio], asyncpg, alembic, pydantic, pydantic-settings, uvicorn), ruff (line-length 100, py312, select E/F/I/UP/B), pytest (testpaths = tests).
- `src/.env.example`: шаблон env (существует; значения не читать в артефактах).
- `opencode.json`: инструкции агентов (`AGENTS.md`, `.planning/architecture.md`).
- `AGENTS.md`: команды разработки, неизменные принципы, архитектурный регламент.

**Core Logic (цель):**
- `src/app/` → нормативно `src/core/`, `src/shared/`, `src/modules/<name>/` (см. целевую структуру выше).

**Testing:**
- `src/tests/test_health.py`: единственный тест (дымовой, FastAPI TestClient).

## Naming Conventions

**Files:**
- Python: snake_case — `main.py`, `test_health.py`, `use_cases/<verb>_<noun>.py` (норматив: `verify_authority.py`, `sign_document.py`).
- Документация/спеки: kebab-case — `project-description.md`, `architecture.md`.

**Directories:**
- Модули — lowercase без подчёркиваний: `identity`, `kyc`, `documents`, `communications`, `tasks`, `accounts`, `credits`, `trade_finance`, `audit`.
- Слои внутри модуля: `api/` или `router.py`, `use_cases/`, `queries/`, `models/` или `models.py`, `schemas/` или `schemas.py`, `repositories/` или `repository.py`.

**Classes / Functions:**
- Классы PascalCase: `<Verb><Noun>UseCase`; функции/переменные snake_case; type hints обязательны на публичных функциях.
- События: `<Entity><PastTenseVerb>Event` (`DocumentSignedEvent`).
- Контракты: `<Module>PublicApiProtocol`.

**Docstrings/comments:** на русском (что делает, параметры, возврат, побочные эффекты); имена сущностей — в терминологии `.planning/architecture.md`.

## Where to Add New Code

**Новый модуль (bounded context):**
1. Создать `src/modules/<name>/`: `router.py`, `schemas.py`, `models.py`, `repository.py`, `public_api.py`, `README.md` (+ `event_handlers.py`, если слушает события).
2. В `public_api.py` определить `<Module>PublicApiProtocol`, зарегистрировать в `module_registry`.
3. Добавить forbidden-контракт в `.importlinter` + имя модуля в `source_modules` других контрактов.
4. `main.py` не править — `discover_modules()` подхватит автоматически.

**Новый endpoint:**
- Implementation: `src/modules/<name>/router.py` (роутер с тегом и явным `response_model`, монтируется под `/api/v1`).
- Схемы запроса/ответа: `src/modules/<name>/schemas.py`.

**Новый сценарий/бизнес-операция:**
- Implementation: `src/modules/<name>/use_cases/<verb>_<noun>.py` — класс `<Verb><Noun>UseCase` с `execute()`.
- Read-only выборка: `src/modules/<name>/queries/<name>.py`.

**Новое доменное событие:**
- Контракт: `src/shared/events.py` (frozen dataclass) — publishing модуль и listener'ы обязаны ссылаться только на него.

**Внешняя интеграция:**
- Порт: `src/core/ports.py` (общий) или `src/modules/<name>/ports.py` (специфичный).
- Адаптер: `src/infrastructure/<area>/<name>_adapter.py` — обязательны боевой и mock; выбор через env-конфиг.

**Utilities:**
- Сквозные механизмы: `src/core/` (кроме доменной логики); синхронные DTO-контракты: `src/shared/dto.py`.

**Миграции:**
- Alembic: `alembic/` (корень репозитория, норматив).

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

**`.planning/`:**
- Purpose: артефакты GSD workflow; Committed: Yes.

---

*Structure analysis: 2026-12-09*
