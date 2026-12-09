# Phase 1: Фундамент ядра (логи + конфиг + БД) - Context

**Gathered:** 2026-12-09
**Status:** Ready for planning

<domain>
## Phase Boundary

Сервис работает с Postgres: структурированное логирование с маскированием ПДн, конфиг из env, alembic-миграции применяются при старте/деплое. Health-эндпоинт подтверждает живость БД.

**Не входит:** UoW, event_bus, модули, авторизация — это следующие микрофазы.

</domain>

<decisions>
## Implementation Decisions

### Логи (structlog)
- **D-01:** Логи пишутся в JSON в stdout И дублируются в файл в dev-режиме. В prod — только stdout (для контейнерного рантайма и Loki). — **Reversibility:** reversible — переключение через env `LOG_FORMAT`
- **D-02:** Request-id генерируется через middleware: если клиент присылает заголовок `X-Request-ID` — используем его, иначе генерируем UUID. Добавляется в каждый лог через contextvar + structlog processor. — **Reversibility:** reversible — легко заменить на только-свой UUID
- **D-03:** Маскирование ПДн: статический allowlist полей в коде (`core/logger.py`) — `fio`, `full_name`, `passport`, `passport_serial`, `passport_number`, `account`, `account_number`, `inn`, `ogrnip`, `kpp`, `phone`, `email`, `birth_date`, `snils`. Значения заменяются на `***`. — **Reversibility:** reversible — список можно расширить
- **D-04:** Маскирование секретов: denylist полей (`password`, `secret`, `token`, `api_key`, `dsn`, `authorization`) — значения заменяются на `***` (как ПДн, не drop). — **Reversibility:** reversible — можно переключить на drop
- **D-05:** Regex-fallback по значениям для ловли ПДн в свободном тексте: российский телефон (`+7…`), серия/номер паспорта (`\d{4}\s?\d{6}`), СНИЛС (`\d{3}-\d{3}-\d{3} \d{2}`), ИНН (10/12 цифр), номера счетов/карт (16–20 цифр). — **Reversibility:** reversible — паттерны можно уточнить

### Конфиг (pydantic-settings)
- **D-06:** Конфигурация загружается из env через `core/config.py` (pydantic-settings). Обязательные переменные: `EX_DB_URL` (DSN Postgres), `VALKEY_URL` (Redis-совместимый URL). Fail-fast при старте без обязательных переменных. — **Reversibility:** reversible — можно добавить дефолты для dev
- **D-07:** Переменные окружения: `EX_DB_NAME`, `EX_DB_USER`, `EX_DB_PASSWORD`, `EX_DB_PORT`, `VALKEY_PASSWORD`, `VALKEY_PORT`, `KC_*` (Keycloak). Дефолты в `.env.example` совпадают с `docker-compose.yml`. — **Reversibility:** reversible

### Alembic (миграции)
- **D-08:** Baseline-миграция создаёт только таблицу `alembic_version` (пустая схема). Таблицы приложения будут мигрироваться по мере появления модулей (identity, kyc, documents и т.д.). — **Reversibility:** reversible — можно добавить таблицы позже
- **D-09:** Миграции применяются отдельно командой `uv run alembic upgrade head` перед стартом сервиса (не блокируют старт приложения). — **Reversibility:** reversible — можно добавить авто-применение
- **D-10:** Alembic инициализируется через `alembic init`, но `env.py` читает DSN из `core/config.py` (не из `alembic.ini`). Единый источник конфига. — **Reversibility:** reversible
- **D-11:** Именование baseline-миграции: `0001_baseline.py` (простой номер + описание). — **Reversibility:** reversible

### the agent's Discretion
- Структура `alembic/versions/` — агент может использовать стандартный Alembic-формат (дата + хеш) вместо `0001_baseline.py`, если сочтёт нужным
- Точные regex-паттерны для ПДн — агент может уточнить по ходу реализации

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Архитектура и регламент
- `.planning/architecture.md` — норматив архитектуры: слои, UoW, Result-паттерн, границы модулей, структура `src/app/core/`
- `AGENTS.md` — архитектурный регламент: §12 (маскирование ПДн в логах), §15 (анти-паттерны)

### Требования
- `.planning/REQUIREMENTS.md` — LOG-01, LOG-02, LOG-03, CFG-01, CFG-02, DB-01, DB-02

### Roadmap
- `.planning/ROADMAP.md` — Phase 1: цель, success criteria, что не входит

### Кодовая база
- `.planning/codebase/ARCHITECTURE.md` — целевая структура слоёв
- `.planning/codebase/CONVENTIONS.md` — конвенции кода (structlog, маскирование, async)
- `.planning/codebase/STACK.md` — стек: FastAPI, SQLAlchemy 2.0, asyncpg, alembic, pydantic-settings

### Инфраструктура
- `docker-compose.yml` — локальная инфраструктура: Postgres 17 (порт 15432), Keycloak, Valkey
- `src/.env.example` — пример переменных окружения

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/app/main.py` — каркас FastAPI с health-эндпоинтом (нужно расширить проверкой БД)
- `src/tests/test_health.py` — дымовой тест health-эндпоинта (базовый пример)
- `src/pyproject.toml` — зависимости: structlog добавлен, prometheus-client добавлен

### Established Patterns
- Async-first: все handler'ы `async def`, SQLAlchemy async (AsyncSession, asyncpg)
- DI через конструктор Use Case (для будущих модулей)
- Ruff: line-length 100, target py312, правила E, F, I, UP, B

### Integration Points
- `core/config.py` — новый файл: pydantic-settings для загрузки env
- `core/database.py` — новый файл: AsyncSession, connection pool
- `core/logger.py` — новый файл: structlog + маскирование ПДн
- `alembic/` — новая директория: миграции

</code_context>

<specifics>
## Specific Ideas

Пользователь хочет, чтобы в dev-режиме логи дублировались в файл (для отладки), а в prod — только stdout (для контейнерного рантайма и Loki). Request-id должен поддерживать заголовок `X-Request-ID` от клиента для сквозной трассировки.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 1-Фундамент ядра (логи + конфиг + БД)*
*Context gathered: 2026-12-09*