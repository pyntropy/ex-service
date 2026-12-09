---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Coding Conventions

**Analysis Date:** 2026-12-09

> Источник истины по конвенциям: `AGENTS.md` (корневой архитектурный регламент) и
> `instructions/coding-conventions.md`. Ниже — конвенции, зафиксированные в спеках,
> и то, что реально реализовано в коде (`src/app/main.py`, `src/tests/test_health.py`).
> Код пока минимальный (greenfield) — новые файлы пиши строго по этим правилам.

## Naming Patterns

**Files:**
- Файлы и директории — snake_case, на английском: `main.py`, `test_health.py`, `uow.py`.
- Use Case файлы — `<verb>_<noun>.py`: `modules/identity/use_cases/verify_authority.py`
  (по регламенту `AGENTS.md` §3: один файл = одно действие).
- Doc-файлы в `instructions/` — kebab-case, на английском (`coding-conventions.md`).

**Functions:**
- snake_case; type hints обязательны на публичных функциях
  (пример: `async def health() -> dict[str, str]:` в `src/app/main.py`).

**Variables:**
- snake_case, на английском.

**Types / Classes:**
- PascalCase: `FastAPI`, `PublicApiProtocol`, `DocumentSignedEvent`.
- События — `<Entity><PastTenseVerb>Event`: `DocumentSignedEvent` (`shared/events.py`).
- Use Case классы — `<Verb><Noun>UseCase` с единственным методом `execute()`.
- Протоколы — `<Module>PublicApiProtocol` (`typing.Protocol`).

**Язык identifiers:** названия переменных, функций, файлов, классов — только
английские. Спец-термины (API, ORM, FastAPI) — на английском.

## Code Style

**Formatting:**
- Ruff format, конфиг в `src/pyproject.toml`: `line-length = 100`,
  `target-version = "py312"`, `src = ["app", "tests"]`.
- Команды (из `src/`): `uv run ruff format app tests`,
  проверка: `uv run ruff format --check app tests` (проходит — 2 файла отформатированы).

**Linting:**
- Ruff lint, `src/pyproject.toml` → `[tool.ruff.lint]`: `select = ["E", "F", "I", "UP", "B"]`
  (pycodestyle, pyflakes, isort, pyupgrade, bugbear).
- Команда (из `src/`): `uv run ruff check app tests` (проходит — "All checks passed!").
- `.importlinter` (контракты границ модулей) — в спеках заявлен, но файла ещё нет;
  см. `CONCERNS.md`/план фаз. Добавь его при первом новом модуле.

## Import Organization

**Порядок (ruff isort, правило `I`):**
1. Stdlib.
2. Сторонние пакеты (`fastapi`, `sqlalchemy`, `pydantic`).
3. Локальные импорты приложения (`from app....` / `from app.core....`).

Импорты внутри `modules/<name>/` — только «вниз»:
- `router.py` → свой `public_api.py` и свои `use_cases/`.
- `public_api.py` → свои `use_cases/` и `shared/dto.py`.
- `event_handlers.py` → `shared/events.py`.

**Path Aliases:**
- Не используются. Корень Python-проекта — `src/`, импорты идут от пакета `app`
  (`from app.main import app` — см. `src/tests/test_health.py`). Все uv-команды
  выполнять из `src/`.

## Error Handling

**Patterns (по `AGENTS.md` §5, Result-паттерн):**
- Ожидаемые доменные ошибки (не найдено, нет прав, лимит) — `Err(...)`, НЕ `raise`.
  `public_api.py` возвращает `Result[T, DomainError]` и не бросает исключений
  для ожидаемых ошибок.
- `raise` — только непредвиденные ошибки (упала БД, баг); их ловит глобальный
  exception handler → 500 без утечки внутренностей.
- `router.py` — единственное место, где `Err` превращается в HTTP-ответ
  (через `_map_*_error`). Формат ошибки наружу — RFC 7807:
  `{"error": {"code": ..., "message": ...}}`.
- Доменные типы ошибок — в `modules/<name>/errors.py` или `core/exceptions.py`.

**Не делать:** `raise HTTPException` внутри use case / сервиса / repository;
возвращать `Response` из бизнес-слоя.

## Logging

**Framework:** structlog (целевой: `core/logger.py` — в спеках; файла ещё нет).

**Patterns:**
- Все логи маскируют ПДн (ФИО, паспорт, счета) — правило `AGENTS.md` §12,
  реализация в `core/logger.py`.
- Критичные операции (подпись, смена статуса KYC, платёжка) порождают событие,
  которое слушает `modules/audit/event_handlers.py`; аудит — append-only.

## Comments

**Язык:** docstring'и и комментарии в коде — на русском
(`instructions/coding-conventions.md` §«Комментарии»).

**When to Comment:**
- Docstring к **каждому** методу/функции: что делает, параметры, возвращаемое
  значение, побочные эффекты. Пример — `health()` в `src/app/main.py`
  (раздел «Возвращает:»).
- Сложные участки бизнес-логики (services / use_cases) пояснять комментариями
  на русском.
- Терминологию в комментариях сверять с `instructions/` — код и спеки говорят
  одними словами (Заявка, Документ, Подписант).

**JSDoc/TSDoc:** не применимо (Python). Использовать Python docstring
(reST-подобный стиль, как в `src/app/main.py`).

## Function Design

**Size:** один Use Case файл = одно действие (`AGENTS.md` §3). Функции короткие;
вся логика сценария — внутри `execute()` у Use Case, `repository.py` только
выполняет запросы.

**Parameters:** зависимости (UoW, порты, чужие `PublicApiProtocol`) — через
конструктор Use Case; никаких глобальных синглтонов. В FastAPI-роутерах —
через `Depends` (например, `Depends(get_current_user)` из `core/security.py`).

**Return Values:**
- Use Case / public_api: `Result[T, DomainError]`, метод `execute()`.
- Repository: доменные модели/DTO, не HTTP-сущности.
- Router: Pydantic-схема ответа через явный `response_model`.

## Module Design

**Структура `src/modules/<name>/` (целевая, `instructions/project-structure.md`):**
`router.py`, `schemas.py`, `models.py`, `repository.py` (private),
`public_api.py`, `event_handlers.py`, `use_cases/`, `queries/`, `ports.py`, `README.md`.

**Exports (публичная поверхность модуля, `AGENTS.md` §2):**
- Публично: `public_api.py`, `schemas.py`, `errors.py`, `models.py` (read-only).
- Приватно (импорт извне запрещён): `repository.py`, `use_cases/`,
  `event_handlers.py`, `queries/`, `ports.py`.
- Чужой модуль используется только через `module_registry.resolve(<Module>PublicApiProtocol)`
  (`core/registry.py`), никогда не импортировать конкретный класс.

**Barrel Files:** не используются (Python); «точка пересечения» модулей —
`shared/events.py` и `shared/dto.py`.

## Прочее (из `instructions/coding-conventions.md`)

- `async def` для FastAPI handler'ов; БД-доступ через async SQLAlchemy
  (`AsyncSession`, asyncpg); sync-вызовы — только через `run_in_threadpool`.
- Конфиг — через `pydantic-settings` (`core/config.py`), без чтения `os.environ`
  в бизнес-коде, без hardcode путей к БД.
- ORM — SQLAlchemy 2.0, generic-типы, код переносим между SQLite и Postgres;
  raw SQL запрещён; миграции — Alembic.
- Записи — только внутри `async with uow:`; `uow.commit()` ровно один раз в конце;
  события публикуются строго после commit (transactional outbox).
- Выбор адаптера (боевой/mock — S3/MinIO, Kafka, КриптоПро, АБС) — через env в
  `core/config.py`, не через `if` в бизнес-коде.

---

*Convention analysis: 2026-12-09*
