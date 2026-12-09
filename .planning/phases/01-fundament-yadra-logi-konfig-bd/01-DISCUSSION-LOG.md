# Phase 1: Фундамент ядра (логи + конфиг + БД) - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-09
**Phase:** 1-Фундамент ядра (логи + конфиг + БД)
**Areas discussed:** Формат логов (structlog), Alembic baseline

---

## Формат логов (structlog)

### Вопрос 1: Формат вывода логов

| Option | Description | Selected |
|--------|-------------|----------|
| JSON везде + переключение через env `LOG_FORMAT` | В dev console-рендер, в prod JSON | |
| Только JSON | Всегда JSON, без переключений | |
| Только console | Человекочитаемый вывод всегда | |

**User's choice:** «ну только не в консоль а в файл на dev как мы потом в loki их потянем из консоли»
**Notes:** Пользователь хочет, чтобы в dev логи шли в файл (не в консоль), а потом из файла подхватывались Loki.

### Вопрос 2: Куда писать логи в dev-режиме

| Option | Description | Selected |
|--------|-------------|----------|
| Всегда JSON в stdout | JSON-строки в stdout; в dev перенаправляешь в файл | |
| JSON в stdout + файл | structlog пишет в stdout И в файл одновременно | ✓ |
| You decide | Решаю сам | |

**User's choice:** JSON в stdout + файл
**Notes:** Дублирование в файл для отладки в dev-режиме.

### Вопрос 3: Request-id

| Option | Description | Selected |
|--------|-------------|----------|
| Middleware + contextvar | FastAPI middleware генерирует UUID | |
| X-Request-ID + fallback | Использовать заголовок от клиента, если есть | ✓ |
| You decide | Решаю сам | |

**User's choice:** X-Request-ID + fallback
**Notes:** Поддержка заголовка `X-Request-ID` от клиента для сквозной трассировки.

### Вопрос 4: Маскирование ПДн — allowlist

| Option | Description | Selected |
|--------|-------------|----------|
| Статический список в коде | Захардкодить список ПДн-полей в core/logger.py | ✓ |
| Конфигурируемый через env | Список полей через env-переменную | |
| You decide | Решаю сам | |

**User's choice:** Статический список в коде
**Notes:** Простой и надёжный подход.

### Вопрос 5: Секреты (denylist)

| Option | Description | Selected |
|--------|-------------|----------|
| Drop (не логировать) | Поля из denylist полностью исключаются | |
| Маскировать *** | Заменять на *** как ПДн | ✓ |
| You decide | Решаю сам | |

**User's choice:** Маскировать ***
**Notes:** Секреты маскируются как ПДн, поле остаётся в логе.

---

## Alembic baseline

### Вопрос 1: Содержание baseline-миграции

| Option | Description | Selected |
|--------|-------------|----------|
| Пустая (только version) | Baseline создаёт только таблицу alembic_version | ✓ |
| Placeholder-таблица | Создать одну тестовую таблицу для smoke-теста | |
| You decide | Решаю сам | |

**User's choice:** Пустая (только version)
**Notes:** Таблицы приложения будут мигрироваться по мере появления модулей.

### Вопрос 2: Применение миграций при старте

| Option | Description | Selected |
|--------|-------------|----------|
| Отдельная команда | `uv run alembic upgrade head` отдельно перед стартом | ✓ |
| Авто при старте | main.py вызывает alembic upgrade head при старте | |
| You decide | Решаю сам | |

**User's choice:** Отдельная команда
**Notes:** Миграции применяются отдельно, не блокируют старт приложения.

### Вопрос 3: Структура alembic/ и DSN

| Option | Description | Selected |
|--------|-------------|----------|
| Из config.py | Alembic читает EX_DB_URL из core/config.py | ✓ |
| Из alembic.ini | Хранить DSN в alembic.ini | |
| You decide | Решаю сам | |

**User's choice:** Из config.py
**Notes:** Единый источник конфига, нет дублирования.

### Вопрос 4: Именование миграции

| Option | Description | Selected |
|--------|-------------|----------|
| 0001_baseline.py | Простой номер + описание | |
| 20261209_hash_baseline.py | Дата + хеш (стандартный Alembic-формат) | |
| You decide | Решаю сам | ✓ |

**User's choice:** You decide
**Notes:** Агент может использовать стандартный Alembic-формат, если сочтёт нужным.

---

## the agent's Discretion

- Структура `alembic/versions/` — агент может использовать стандартный Alembic-формат (дата + хеш) вместо `0001_baseline.py`
- Точные regex-паттерны для ПДн — агент может уточнить по ходу реализации

## Deferred Ideas

None — discussion stayed within phase scope.