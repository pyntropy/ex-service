# Design

## Context

См. proposal.md — Why. Текущее состояние: `src/pyproject.toml` уже содержит `alembic>=1.14`, `sqlalchemy[asyncio]>=2.0`, `asyncpg>=0.30`, `pydantic-settings>=2.6`; в `src/app/` только `main.py` с health-эндпоинтом; `src/app/core/` отсутствует. Норматив — `.planning/architecture.md` (целевая структура: `src/app/core/config.py`, `src/alembic/` с `env.py`, `versions/`, `alembic.ini`).

Залоченные решения GSD-фазы 1 (`.planning/phases/01-.../01-CONTEXT.md`), которые дизайн обязан унаследовать:
- **D-06:** обязательные `EX_DB_URL`, `VALKEY_URL` без дефолтов; fail-fast при старте.
- **D-08:** baseline создаёт только `alembic_version`, пустая схема.
- **D-09:** миграции применяются командой `uv run alembic upgrade head` из `src/` (без флагов), вне lifespan приложения.
- **D-10:** DSN читает `env.py` из `app.core.config.get_settings()`, не из `alembic.ini`.
- **D-11:** имя baseline-миграции — `0001_baseline.py`.

## Goals / Non-Goals

**Goals:**
- Минимальный `app/core/config.py` (Settings + get_settings) — чтобы env.py мог работать с БД.
- Alembic-фундамент, применяемый одной командой из `src/`.
- Async-окружение миграций (`create_async_engine` + `run_sync`), offline-режим с тем же DSN.
- Единый источник DSN — конфиг приложения; отсутствие хардкода секретов.
- Идемпотентность и round-trip, подтверждённые unit-тестом и live-проверкой.

**Non-Goals:**
- Таблицы бизнес-модулей (identity, kyc, documents…) — следующие фазы.
- Автоприменение миграций при старте приложения, health-проверка БД (DB-01).
- `core/database.py` (engine/session-фабрики), маскирование ПДн, request-id middleware — GSD-планы 01-01/01-02/01-04, отложены.
- Генерация миграций из моделей (autogenerate) — не нужна, пока нет моделей.

## Decisions

### 1. `alembic.ini` в `src/alembic.ini`, а не внутри `src/alembic/`

`uv run alembic` ищет `alembic.ini` в cwd, а запуск из `src/` — залоченная команда D-09. В целевом дереве `architecture.md` ini лежит внутри `alembic/` — это расхождение фиксируется как осознанное (приоритет D-09), reversible: перенос ini внутри `alembic/` возможен с флагом `-c`/`--name`.

**Альтернатива:** ini внутри `alembic/` + запуск с `alembic -c alembic/alembic.ini` — отклонено, ломает залоченную команду.

### 2. Async-вариант env.py

Стандартный async-шаблон Alembic: `create_async_engine(settings.ex_db_url, poolclass=pool.NullPool)` → `async with connectable.connect()` → `connection.run_sync(do_run_migrations)`; `asyncio.run()` снаружи. Offline-режим берёт url из тех же настроек. `target_metadata = None` — DeclarativeBase появится с первыми модулями; autogenerate сейчас не нужен.

**Альтернатива:** sync-вариант (psycopg2) — отклонено, проект async-first (AGENTS.md, SQLAlchemy 2.0 async).

### 3. `sqlalchemy.url` пустой в alembic.ini

DSN — из `get_settings()` (D-10). Пустое поле + русский комментарий в ini: единый источник конфига, секреты не дублируются, вывод миграций не содержит DSN.

### 4. Baseline `0001_baseline.py` — no-op

`revision = "0001"`, `down_revision = None`, `upgrade()/downgrade()` — `pass` с русским docstring. Таблицу `alembic_version` создаёт сам Alembic. Это фиксирует «нулевую» ревизию: будущие миграции цепляются `down_revision = "0001"`.

**Альтернатива:** формат `<дата>_<хеш>.py` из дефолтного init — отклонено ради читаемого номера (D-11) и детерминированного имени для unit-тестов.

### 5. Unit-тесты без БД

`tests/unit/test_baseline.py` загружает модуль миграции через `importlib.util.spec_from_file_location` (путь от `parents[2] = src/`) и проверяет revision/no-op/имя файла. Round-trip (downgrade → upgrade → current) проверяется live-командами на поднятом compose — это verification-шаг, не unit-тест (архитектура: unit без БД).

### 6. Минимальный config.py (D-06, CFG-01/CFG-02)

Класс `Settings(BaseSettings)` с `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")`. Обязательные поля БЕЗ дефолтов: `ex_db_url: str`, `valkey_url: str` (pydantic-settings мапит `EX_DB_URL`/`VALKEY_URL` регистронезависимо). Опциональные: `app_env: Literal["dev", "prod"] = "dev"`, `log_format: Literal["json", "console"] = "json"` (понадобятся в后续 планах). Функция `get_settings() -> Settings` с `functools.lru_cache`. `ValidationError` при отсутствии обязательных env пробрасывается на старте (fail-fast).

**Альтернатива:** отложить config.py и писать env.py с захардкоженным DSN — отклонено, нарушает D-10 и принцип «боевое окружение с первого коммита».

## Risks / Trade-offs

- [Пары settings/ex_db_url могут протечь в лог] → env.py не логирует settings; grep-гейт на отсутствие `postgresql://` в ini.
- [Повторный `upgrade head` на применённой схеме не печатает "Running upgrade"] → fails_when-гейт плана 01-03 не должен требовать эту строку при повторном прогоне (уже отмечено как warning ревизора).
- [docker compose не поднят] → precondition live-проверок: `docker exec ex-postgres pg_isready -U ex_service -d ex_service`.
- [pydantic ValidationError печатает input_value] → зафиксировать наблюдение в SUMMARY; маскирование ошибок конфига — не расширять scope здесь (flagged assumption CFG-02).

## Migration Plan

1. Реализовать `src/app/core/config.py` (Settings + get_settings).
2. Реализовать файлы alembic (ini, env.py, script.py.mako, versions/0001_baseline.py).
3. Поднять инфраструктуру: `docker compose up -d` (postgres 15432).
4. `cd src && uv run alembic upgrade head` → проверить `current` = `0001 (head)`, в `public` ровно одна таблица.
5. Round-trip: `downgrade base` → `upgrade head` → `current`.
6. Rollback: удаление `src/alembic.ini`, `src/alembic/`, `src/app/core/config.py` + `DROP TABLE alembic_version` на чистой схеме БД — изменения полностью обратимы.

## Open Questions

Нет — все решения унаследованы от D-06, D-08..D-11 и architecture.md.