---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
<!-- refreshed: 2026-12-09 -->
# Architecture

**Analysis Date:** 2026-12-09

## Статус

Проект greenfield: реальный код — только каркас FastAPI (`src/app/main.py`) и дымовой тест (`src/tests/test_health.py`).
Целевая архитектура зафиксирована в `AGENTS.md` (архитектурный регламент) и `instructions/architecture.md`; она описана ниже как нормативная — planner/executor должен писать код именно в этих слоях.

## System Overview

```text
┌─────────────────────────────────────────────────────────────┐
│                    HTTP-слой (FastAPI)                        │
│  `src/app/main.py` — сборка приложения, exception handlers    │
├──────────────────┬──────────────────┬───────────────────────┤
│  modules/identity│  modules/kyc     │  modules/documents …  │
│  `src/app/modules/*/router.py`          │  (вертикальные         │
│                  │                  │   bounded contexts)    │
└────────┬─────────┴────────┬─────────┴──────────┬────────────┘
         │                  │                     │
         ▼                  ▼                     ▼
┌─────────────────────────────────────────────────────────────┐
│              Use Cases / public_api (бизнес-логика)           │
│  `src/app/modules/*/use_cases/`, `src/app/modules/*/public_api.py`    │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│  core (UoW, event_bus, registry, result) + repository (ORM)   │
│  `src/app/core/`, `src/app/modules/*/repository.py`                   │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│  infrastructure / БД (порты → адаптеры; Postgres, S3/MinIO)   │
│  `src/app/infrastructure/`, `docker-compose.yml` (Postgres 17)    │
└─────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Компонент | Ответственность | Файл |
|-----------|----------------|------|
| Точка входа FastAPI | Создание `FastAPI`, монтирование роутеров под `/api/v1`, глобальные exception handlers, `discover_modules()` | `src/app/main.py` |
| Роутер модуля | Приём request, валидация Pydantic-схемами, вызов use_cases, `Err → HTTPException` (RFC 7807) | `src/app/modules/<name>/router.py` |
| Use Case | Одно действие = один файл; бизнес-логика в `execute()`, возвращает `Result[T, DomainError]`, знает только про DTO | `src/app/modules/<name>/use_cases/` |
| Public API модуля | Единственная публичная точка входа для других модулей; `Protocol` + регистрация в `ModuleRegistry` | `src/app/modules/<name>/public_api.py` |
| Repository | Только запросы через SQLAlchemy 2.0 ORM; без бизнес-логики и без commit() | `src/app/modules/<name>/repository.py` |
| ORM-модели | Таблицы модуля | `src/app/modules/<name>/models.py` |
| Схемы | Pydantic DTO (вход/выход, синхронные контракты) | `src/app/modules/<name>/schemas.py` |
| Ядро | UoW, event_bus (публикация после commit), ModuleRegistry, Result, config, security, логгер с маскированием ПДн | `src/app/core/` |
| Адаптеры | Реализации портов: S3/MinIO, Kafka, КриптоПро, АБС — боевой + mock | `src/app/infrastructure/` |
| Shared | Контракты событий (`shared/events.py`) и синхронных вызовов (`shared/dto.py`) | `src/app/shared/` |

## Pattern Overview

**Overall:** модульная слоистая архитектура (bounded contexts + Result-паттерн + transactional outbox)

**Key Characteristics:**
- Направление зависимостей только вниз: `api (router) → modules/* (use_cases, public_api) → core / infrastructure → shared`.
- Вертикальные модули: каждый бизнес-домен (`identity`, `kyc`, `documents`, `communications`, `tasks`, `accounts`, `credits`, `trade_finance`, `audit`) изолирован, наружу торчит только `public_api.py`.
- Ожидаемые ошибки — `Err(...)` (Result-паттерн), не `raise`; unexpected — `raise` → глобальный handler → 500.
- Записи — только внутри `async with uow:`; события публикуются строго после `uow.commit()` (transactional outbox).
- Границы принуждаются автоматически: `.importlinter` + `tests/test_architecture.py` (lint-imports как тест).
- Автообнаружение: `main.py` сканирует `src/app/modules/*`, добавление модуля не требует правки `main.py`.

## Layers

**HTTP-слой (router):**
- Purpose: приём request, валидация, маппинг `Err → HTTPException`, формат ошибок RFC 7807 `{"error": {"code": ..., "message": ...}}`.
- Location: `src/app/modules/<name>/router.py`
- Depends on: свой `public_api.py`, свои `use_cases/`
- Used by: FastAPI (через `APIRouter`)

**Use Case слой:**
- Purpose: бизнес-правила сценария; один файл = одно действие (`<verb>_<noun>.py`, класс `<Verb><Noun>UseCase.execute()`).
- Location: `src/app/modules/<name>/use_cases/`
- Depends on: `schemas.py`/`shared/dto.py`, repository, порты, `PublicApiProtocol` других модулей — всё через конструктор (DI, без синглтонов).
- Запрещено: знать про HTTP/Request/Response, глобальные синглтоны, if/else по типу адаптера.

**Repository слой:**
- Purpose: только запросы к данным через SQLAlchemy 2.0 ORM (`select()`, `AsyncSession`).
- Location: `src/app/modules/<name>/repository.py` (приватный файл модуля)
- Запрещено: raw SQL, бизнес-логика, commit() внутри repository, `select()` по чужим таблицам.

**Core / Infrastructure:**
- Purpose: `core/` — механизмы фреймворка (UoW, event_bus, registry, result, config, security, logger, exceptions, ports); `infrastructure/` — адаптеры внешних систем.
- Location: `src/app/core/`, `src/app/infrastructure/`
- Запрещено: `core/` не импортирует `modules/` или `infrastructure/`; `infrastructure/` не импортирует `modules/` (только порты).

**Shared:**
- Purpose: единственная точка пересечения модулей — контракты событий (`frozen dataclass`, имена `<Entity><PastTenseVerb>Event`) и синхронных вызовов.
- Location: `src/app/shared/events.py`, `src/app/shared/dto.py`

## Data Flow

### Целевой путь записи (создание заявки)

1. POST-запрос → `router.py` модуля (валидация Pydantic-схемой) (`src/app/modules/<name>/router.py`)
2. Router вызывает Use Case с DTO (`src/app/modules/<name>/use_cases/<verb>_<noun>.py`)
3. Use Case открывает `async with uow:`, выполняет repository-операции, накапливает доменные события, один `uow.commit()`
4. После commit события публикуются в `event_bus` → слушают `audit/event_handlers.py` и другие модули
5. `Ok(...)` → router строит response; `Err(...)` → uow.rollback(), события не публикуются, router мапит ошибку в HTTP (RFC 7807)

### Чтение (CQRS-lite)

1. GET-запрос → `router.py`
2. Вызов `queries/<name>.py` — только выборки и маппинг в DTO, без UoW и бизнес-правил
3. Response через `response_model`

**State Management:**
- Состояние — в Postgres; транзакционная граница = UoW Use Case'а.
- Временное состояние между модулями — только через события (`shared/events.py`) или синхронные вызовы через `public_api`/`shared/dto.py`.

## Key Abstractions

**Result[T, DomainError]:**
- Purpose: ожидаемые ошибки как значения, без исключений
- Файл: `src/app/core/result.py` (нормативно)
- Примеры применения: каждый `UseCase.execute()`

**Unit of Work + Domain Events:**
- Purpose: ACID-граница записи + отложенная публикация событий после commit
- Файл: `src/app/core/uow.py`, `src/app/core/event_bus.py`

**ModuleRegistry + Protocol-контракты:**
- Purpose: слабая связанность модулей; consumers зависят от `Protocol`, а не от классов
- Файл: `src/app/core/registry.py`; пример контракта: `<Module>PublicApiProtocol` в `public_api.py` каждого модуля
- Регистрация: `module_registry.register_contract(...)`; получение: `module_registry.resolve(...)` (никогда не возвращает None)

**Порты и адаптеры:**
- Purpose: внешние системы (S3/MinIO, Kafka, КриптоПро, АБС) за интерфейс; боевой и mock-адаптер обязательны
- Файлы: `src/app/core/ports.py` (общие: `FileStoragePort`, `MessageBrokerPort`), `src/app/modules/<name>/ports.py` (специфичные), `src/app/infrastructure/<area>/<name>_adapter.py`
- Выбор адаптера — через `config.py` (env), не через if в бизнес-коде

## Entry Points

**FastAPI app:**
- Location: `src/app/main.py` (существует; содержит только health-эндпоинт `GET /api/v1/health`)
- Triggers: `uv run uvicorn app.main:app` из `src/`
- Responsibilities: создание приложения, монтирование роутеров, глобальные exception handlers, (цель) `discover_modules()` — авто-импорт `models.py`, `public_api.py`, `event_handlers.py`, `router.py` каждого модуля

**Локальная инфраструктура:**
- Location: `docker-compose.yml` (корень репозитория)
- Triggers: `docker compose up -d`
- Responsibilities: postgres 17 (БД сервиса, хост 15432), postgres 17 + Keycloak (IdP, 18080), valkey 8 (кэш/брокер Celery, 16379), valkey-admin (18081)

**Тесты:**
- Location: `src/tests/` (сейчас `src/tests/test_health.py`)
- Triggers: `uv run pytest` из `src/`

## Architectural Constraints

- **Threading:** async-first — `async def` handler'ы, async SQLAlchemy (`AsyncSession`, asyncpg для Postgres); sync-вызовы только через `run_in_threadpool`.
- **Global state:** запрещены модульные синглтоны; зависимости — только DI через конструктор Use Case.
- **Circular imports:** запрещены на уровне регламента; принуждаются `.importlinter` (`tests/test_architecture.py`).
- **Импорты:** только «вниз» и только через `public_api` чужих модулей; `src/app/modules/*` не импортирует `infrastructure/` напрямую (только порты).
- **Переносимость БД:** код переносим между SQLite и Postgres — generic-типы SQLAlchemy, без диалект-специфики (по `instructions/architecture.md`).
- **Audit:** `audit_logs` — append-only, UPDATE/DELETE запрещены; критичные операции обязаны порождать событие для `audit/`.
- **Персональные данные:** логирование только через `core/logger.py` с маскированием (ФИО, паспорт, счета).
- **Frontend:** UI-код в этом репозитории запрещён (отдельный Vue-проект).

## Anti-Patterns

### Бизнес-логика в router или repository

**What happens:** правила сценария «живут» в endpoint-е или в запросах к БД.
**Why it's wrong:** нарушается регламент (AGENTS.md §15); Use Case становится непроверяемым без HTTP/БД.
**Do this instead:** вся логика сценария — в `execute()` Use Case'а (`src/app/modules/<name>/use_cases/`); router только мапит `Err → HTTPException`.

### Публикация события до commit / commit внутри repository

**What happens:** события уходят подписчикам до фиксации транзакции (или repository коммитит сам).
**Why it's wrong:** ломает transactional outbox — подписчики могут обработать откатанные данные.
**Do this instead:** события накапливаются в uow, публикуются строго после `uow.commit()` (`src/app/core/event_bus.py`); `uow.commit()` ровно один раз в конце успешного сценария.

### raise для ожидаемых доменных ошибок

**What happens:** «не найдено», «нет прав», «лимит» бросаются как исключения.
**Why it's wrong:** unexpected-ошибки перемешиваются с доменными; Result-паттерн теряет смысл.
**Do this instead:** `Err(...)` для ожидаемых, `raise` только для непредвиденных (упала БД, баг) → глобальный handler → 500.

### Прямой импорт чужого repository/use_cases/models для записи

**What happens:** модуль A импортирует приватные файлы модуля B.
**Why it's wrong:** разрушает изоляцию bounded contexts; import-linter уронит CI.
**Do this instead:** только `module_registry.resolve(<Module>PublicApiProtocol)` и его методы.

## Error Handling

**Strategy:** Result-паттерн + единый наружный формат RFC 7807.

**Patterns:**
- Ожидаемые ошибки → `Err(DomainError)` из Use Case'а; router — единственное место конвертации в HTTP.
- Unexpected → `raise` → глобальный exception handler в `main.py` → 500 без утечки внутренностей.
- Формат: `{"error": {"code": ..., "message": ...}}`.
- Доменные типы ошибок — `errors.py`/`core/exceptions.py` (норматив, файлы появятся по мере роста кода).

## Cross-Cutting Concerns

**Logging:** `src/app/core/logger.py` — structlog + маскирование ПДн (норматив; файл ещё не создан).
**Validation:** только Pydantic-схемы из `schemas.py`; dict «на глаз» запрещён.
**Authentication:** JWT — `src/app/core/security.py` (норматив), текущий пользователь — `Depends`; IdP — Keycloak (см. `docker-compose.yml`).

---

*Architecture analysis: 2026-12-09*
