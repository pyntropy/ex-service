# Database Migrations Specification

## Purpose

Жизненный цикл схемы БД ex-service: инициализация Alembic, baseline-миграция, единый источник DSN из конфига и идемпотентное применение миграций без создания таблиц приложения.

## Requirements

### Requirement: Alembic инициализирован для проекта

Проект SHALL содержать инициализированный Alembic (скрипты миграций, конфигурационный файл и env-окружение), установленный в корень Python-проекта `src/`, чтобы миграции применялись командой `uv run alembic` из каталога `src/` без дополнительных флагов.

#### Scenario: Инициализация выполнена

- **WHEN** после применения изменения из каталога `src/` выполняется `uv run alembic current`
- **THEN** команда завершается с кодом 0 и показывает применённую ревизию `0001 (head)`

### Requirement: Конфигурация загружается из env

Сервис SHALL загружать конфигурацию из переменных окружения через pydantic-settings (`app.core.config`). Обязательные поля `ex_db_url` и `valkey_url` MUST быть объявлены без дефолтов — приложение не стартует при их отсутствии (fail-fast). Ни один DSN/пароль не SHALL храниться в коде в открытом виде.

#### Scenario: Fail-fast при отсутствии обязательных env

- **WHEN** приложение стартует без `EX_DB_URL` или без `VALKEY_URL`
- **THEN** происходит `pydantic.ValidationError` с именами недостающих полей, и процесс не запускается

#### Scenario: Конфиг с обязательными env

- **WHEN** `EX_DB_URL` и `VALKEY_URL` выставлены в env
- **THEN** `get_settings()` возвращает `Settings` с корректными `ex_db_url`/`valkey_url`; повторный вызов отдаёт тот же экземпляр (lru_cache)

#### Scenario: Опциональные поля с дефолтами

- **WHEN** `APP_ENV` и `LOG_FORMAT` не выставлены
- **THEN** `app_env == "dev"`, `log_format == "json"` по умолчанию

### Requirement: DSN берётся из единого источника конфига

Env-окружение миграций MUST читать строку подключения к БД из настроек приложения (`app.core.config.get_settings()`), а не из `alembic.ini`. В `alembic.ini` значение `sqlalchemy.url` SHALL быть пустым; DSN и пароль не SHALL храниться в файлах репозитория в открытом виде и не SHALL попадать в вывод миграций.

#### Scenario: DSN читается из конфига

- **WHEN** миграция применяется к БД
- **THEN** подключение устанавливается по строке из настроек приложения, а в `alembic.ini` отсутствует значение `sqlalchemy.url` (пустое поле)

#### Scenario: Пароль не светится в выводах

- **WHEN** выполняются команды `alembic upgrade head`, `alembic current`, `alembic downgrade base`
- **THEN** в stdout нет DSN с паролем и нет строки с `postgresql://` в значении `sqlalchemy.url`

### Requirement: Baseline-миграция создаёт пустую схему

Baseline-миграция `0001` SHALL быть пустой (upgrade/downgrade — no-op) и MUST создавать только таблицу `alembic_version` средствами Alembic. Таблицы бизнес-модулей baseline SHALL НЕ создавать — их миграции появятся в последующих фазах.

#### Scenario: Применение baseline на новую БД

- **WHEN** на пустую схему БД (без таблиц приложения) применяется `alembic upgrade head`
- **THEN** в схеме `public` появляется ровно одна таблица `alembic_version` и никаких других таблиц

#### Scenario: Structure baseline зафиксирован тестом

- **WHEN** запускаются unit-тесты структуры baseline без подключения к БД
- **THEN** тесты проверяют revision `0001`, `down_revision = None`, no-op поведение upgrade/downgrade и имя файла `0001_baseline.py`, и все проходят

### Requirement: Миграции применяются отдельно от старта приложения

Миграции SHALL применяться отдельной командой `uv run alembic upgrade head` из `src/` до старта сервиса; в lifespan приложения миграции MUST НЕ внедряться.

#### Scenario: Старт приложения не трогает миграции

- **WHEN** приложение FastAPI стартует
- **THEN** в его生命周期 нет вызовов alembic upgrade; миграции применяются только явной командой

### Requirement: Идемпотентное применение и round-trip

Повторное применение `alembic upgrade head` на уже применённой схеме SHALL быть no-op (без ошибок). Round-trip `alembic downgrade base` → `alembic upgrade head` MUST работать: downgrade удаляет `alembic_version`, повторный upgrade восстанавливает ревизию `0001`.

#### Scenario: Повторный upgrade идемпотентен

- **WHEN** `alembic upgrade head` выполняется повторно на уже применённой схеме
- **THEN** команда завершается с кодом 0 без сообщения о применении ревизии

#### Scenario: Round-trip down и up

- **WHEN** выполняются `alembic downgrade base`, затем `alembic upgrade head`, затем `alembic current`
- **THEN** финальный вывод содержит `0001 (head)`, а после downgrade таблица `alembic_version` отсутствует в схеме `public`