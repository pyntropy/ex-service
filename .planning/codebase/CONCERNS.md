---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# Codebase Concerns

**Analysis Date:** 2026-12-09

## Tech Debt

**Архитектурный регламент описан, но не реализован (нет кода модулей):**
- Issue: `instructions/project-structure.md` и AGENTS.md фиксируют целевую структуру (`src/core/`, `src/modules/`, `src/shared/`, `src/infrastructure/`), но в `src/app/` только один файл `main.py` (health-эндпоинт). Ни `core/config.py`, ни `core/database.py`, ни `modules/`, ни UoW, ни event_bus — ничего из регламента.
- Files: `src/app/main.py`, `instructions/project-structure.md`, `AGENTS.md`
- Impact: каждый новый модуль будет придумывать свою структуру; расхождение между документированным контрактом и реальностью растёт с каждым коммитом.
- Fix approach: первый код-фазой создать каркас `src/app/core/` (config, database, exceptions, result) и один эталонный модуль по регламенту, дальше по нему шаблонизировать остальные.

**Документация расходится с фактическим кодом (двойной регламент слоёв):**
- Issue: `AGENTS.md` содержит два несовместимых набора правил: (1) слои controller → service → repository с `modules/<name>/api|services|repositories/`; (2) «Архитектурный регламент bank-edo-backend» с `router.py → use_cases/ → public_api.py`, UoW, `Result[T, DomainError]`, ModuleRegistry, import-linter. Это разные проекты/регламенты, склеенные в один файл. `instructions/coding-conventions.md` описывает первый вариант (service/repository), регламент в AGENTS.md — второй (use cases, UoW, public_api).
- Files: `AGENTS.md`, `instructions/coding-conventions.md`, `instructions/project-structure.md`
- Impact: агент или разработчик не может определить, какой из двух регламентов соблюдать; риск реализовать слой «service/repository» вместо «use_cases/public_api» и наоборот.
- Fix approach: оставить один регламент (судя по `project-structure.md` — use_cases/UoW/public_api), удалить дублирующий текст из `coding-conventions.md` или явно связать документы.

**`.env.example` отсутствует:**
- Issue: `docker-compose.yml` (строка 3) ссылается на `.env.example`, `AGENTS.md` обещает «Переменные — из `.env` (см. `src/.env.example`)», но `src/.env.example` в репозитории нет.
- Files: `src/.env.example` (отсутствует), `docker-compose.yml`
- Impact: новый разработчик не узнает полный набор переменных (`EX_DB_*`, `KC_*`, `VALKEY_*`, будущие `DATABASE_URL`); дефолты в compose маскируют проблему.
- Fix approach: создать `src/.env.example` со всеми переменными и комментариями до появления первого модуля с конфиг-загрузкой.

**Конфиг-загрузка не реализована, хотя зависимости объявлены:**
- Issue: `pyproject.toml` включает `pydantic-settings`, `sqlalchemy[asyncio]`, `asyncpg`, `alembic` — ни один не используется: нет `core/config.py`, `core/database.py`, каталога `alembic/`.
- Files: `src/pyproject.toml`, `src/app/main.py`
- Impact: неиспользуемые зависимости усложняют аудит и lock-файл; при появлении первого модуля легко захардкодить DSN, нарушив правило «параметры только из env».
- Fix approach: создать `src/app/core/config.py` на pydantic-settings и `core/database.py` с AsyncSession в первой же код-фазе; alembic инициализировать (`uv run alembic init`) сразу.

## Known Bugs

**Не обнаружено:** в текущем коде (`src/app/main.py`, `src/tests/test_health.py`) ошибок нет; `ruff check` и `pytest` проходят (1 тест, 1 дымовой).

## Security Considerations

**Дефолтные пароли в `docker-compose.yml`:**
- Risk: compose задаёт дефолты `POSTGRES_PASSWORD: ex_service_dev`, `KC_BOOTSTRAP_ADMIN_PASSWORD: admin_dev`, `VALKEY_PASSWORD: valkey_dev`. Если compose поднят в общем окружении без `.env`, сервисы слушают порты 15432/18080/16379 с предсказуемыми паролями.
- Files: `docker-compose.yml` (строки 17, 58, 86, 104)
- Current mitigation: пароли только в dev-режиме, хост-порты нестандартные.
- Recommendations: при появлении боевого окружения обязать `.env` без дефолтов (`${EX_DB_PASSWORD:?...}`), запретить `start-dev` у Keycloak в проде.

**Аутентификация отсутствует, хотя Keycloak уже в инфраструктуре:**
- Risk: сервис не имеет ни JWT-проверки, ни интеграции с Keycloak; первый же приватный эндпоинт может быть выложен без авторизации.
- Files: `src/app/main.py`, `docker-compose.yml`
- Current mitigation: есть только публичный `/api/v1/health`.
- Recommendations: до первого реального эндпоинта реализовать `core/security.py` (JWT, `Depends(get_current_user)`) по AGENTS.md §12.

**PII-маскирование не реализовано:**
- Risk: регламент требует маскирования ПДн во всех логах (ФИО, паспорт, счета), но логгера нет вообще — первый лог с данными клиента уйдёт немаскированным.
- Files: `src/app/` (отсутствует `core/logger.py`)
- Current mitigation: логирование как таковое не используется.
- Recommendations: заложить `core/logger.py` со structlog и маскированием до появления бизнес-данных.

## Performance Bottlenecks

**Не обнаружено:** кодовая база — один health-эндпоинт, синхронных блокирующих вызовов и тяжёлых операций нет. Потенциальный риск на будущее: sync-вызовы в async-контексте при интеграции с АБС/КриптоПро — по регламенту только через `run_in_threadpool`.

## Fragile Areas

**Хрупкость инфраструктуры: нет CI, нет миграций:**
- Files: `docker-compose.yml`, `src/pyproject.toml` (отсутствует `.importlinter`, `tests/test_architecture.py`, `alembic/`)
- Why fragile: AGENTS.md §10–11 и §13 требуют import-linter-контрактов и теста границ, но эти файлы не созданы — границы модулей пока не принуждаются автоматически, только текстом регламента. CI отсутствует («CI пока нет» — AGENTS.md), значит нарушение границ не блокируется до слияния.
- Safe modification: любой новый модуль добавлять вместе с `.importlinter`-контрактом и `tests/test_architecture.py`, иначе границы держатся только на дисциплине.
- Test coverage: 1 smoke-тест (`src/tests/test_health.py`); структура `tests/unit/`, `tests/integration/` из регламента не заведена.

**Версии образов `latest`:**
- Files: `docker-compose.yml` (строки 46, 99: `keycloak:latest`, `valkey/valkey-admin:latest`)
- Why fragile: плавающий тег `latest` меняет поведение локальной инфраструктуры без ведома разработчика (Keycloak `start-dev` и health-check через `/dev/tcp` завязаны на конкретную сборку — см. комментарий на строках 65–66).
- Safe modification: пинить тег образов (например `quay.io/keycloak/keycloak:26.x`).
- Test coverage: нет.

## Scaling Limits

**Не применимо:** система не имеет нагрузки и кода; лимитов масштабирования нет. Единственный заметный факт: Keycloak в dev-режиме (`start-dev`) не пригоден для нагрузки — только локальная разработка.

## Dependencies at Risk

**Не обнаружено критичного:** зависимости свежие и мейнтейнимые (`fastapi>=0.115`, `sqlalchemy[asyncio]>=2.0`, `asyncpg>=0.30`, `alembic>=1.14`, `pydantic>=2.9`). Замечания:
- `httpx` + `starlette.testclient` дают `StarletteDeprecationWarning` («install `httpx2` instead») при прогоне pytest — следить за совместимостью при обновлении FastAPI/Starlette.
- `keycloak:latest` / `valkey/valkey-admin:latest` в compose — неуправляемые версии (см. выше).

## Missing Critical Features

**Каркас приложения пуст (greenfield):**
- Problem: нет ни одного бизнес-модуля, БД-слоя, DI, exception-обработчиков, конфигурации. `main.py` — только `FastAPI()` + health.
- Files: `src/app/main.py`
- Blocks: всё, что начинается после health-эндпоинта: регистрация контрактов модулей (`discover_modules()`), монтирование роутеров под `/api/v1`, RFC 7807 error handling, UoW, события, audit.

**Отсутствуют тулинг-контракты границ:**
- Problem: `.importlinter`, `tests/test_architecture.py`, `alembic/`, `docker-compose` для MinIO/Kafka (упомянуты в `project-structure.md`) не созданы.
- Blocks: автоматическое принуждение границ модулей и миграции схемы; без них регламент исполняется только вручную на ревью.

## Test Coverage Gaps

**Покрыто только живость сервиса:**
- What's not tested: конфигурация, БД, любой бизнес-код (его ещё нет), поведение при ошибках, интеграционные сценарии.
- Files: `src/tests/test_health.py` (единственный тест), отсутствует `src/tests/unit/`, `src/tests/integration/`
- Risk: при появлении первого модуля тестовая обвязка (FakeUoW, тестовая БД) будет писаться с нуля, велик соблазн покрыть только success-путь (нарушение AGENTS.md §13: «Каждый Use Case обязан иметь unit-тест на успех и на каждый Err-сценарий»).
- Priority: High — заложить структуру `tests/unit/` + `tests/integration/` и тест границ (`test_architecture.py`) одновременно с первым модулем.

---

*Concerns audit: 2026-12-09*
