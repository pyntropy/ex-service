# Design

## Context

См. proposal.md. Таблицы `users` (0002) и `auth_sessions` (0003) уже созданы. Модуль `identity` существует. Архитектура: модуль `audit` для审计ирования (architecture.md §12: audit_logs append-only).

Решения из draft.md §4.3:
- UUID v7 для PK.
- `event_type`: ip_blocked, account_locked, account_unlocked, ip_unblocked, risk_alert.
- `subject_type`: ip, account, user.
- `subject_hash`: HMAC-SHA256 субъекта (защита ПДн — не храним открытый IP/логин).
- `ip_address`: inet (Postgres тип для IP).
- `details`: jsonb (причина, порог, срабатывание).
- Append-only: только INSERT, UPDATE/DELETE запрещены.

**Порядок колонок:** id → даты (created_at) → данные (event_type, subject_type, subject_hash, ip_address, details).

## Goals / Non-Goals

**Goals:**
- Таблица `security_events` с миграцией.
- Модель SQLAlchemy `SecurityEvent` (новый модуль `audit`).
- Репозиторий (только create, append-only).
- Unit-тесты (FakeUoW).

**Non-Goals:**
- Асинхронная запись через event bus (группа 5).
- Триггеры блокировок (группа 5).
- Admin-разблокировка (группа 5).
- Аудит всех событий (только вердикты защиты).

## Decisions

### D-1: Новый модуль `audit` (по architecture.md)

**Решение:** создать модуль `src/app/modules/audit/` с `models.py`, `repository.py`.

**Почему:** architecture.md §12: «audit_logs — append-only». `security_events` — журнал вердиктов защиты, логично держать в модуле `audit`.

**Альтернативы:** добавить в `identity` (нарушает границу модулей — audit ≠ identity).

### D-2: Append-only — только INSERT, UPDATE/DELETE запрещены

**Решение:** репозиторий содержит только метод `create()`. Методы update/delete отсутствуют. На уровне БД — триггер или CHECK constraint (опционально).

**Почему:** draft.md §4.3: «Write-only: UPDATE/DELETE запрещены». Журнал вердиктов — неизменяемая история.

**Альтернативы:** разрешить UPDATE (нарушает append-only).

### D-3: subject_hash — HMAC-SHA256 субъекта

**Решение:** поле `subject_hash` типа bytea содержит HMAC-SHA256 от субъекта (IP, логин, user_id). Ключ HMAC — из env (`SECURITY_EVENT_HMAC_KEY`).

**Почему:** защита ПДн — не храним открытый IP/логин в журнале. HMAC позволяет сопоставлять события по субъекту, не раскрывая его.

**Альтернативы:** открытый IP/логин (нарушение ПДн), хеш без ключа (легко подобрать).

### D-4: ip_address — inet (Postgres тип)

**Решение:** поле `ip_address` типа `inet` (Postgres).

**Почему:** inet — нативный тип для IP-адресов, поддерживает индексацию и сравнение.

**Альтернативы:** text (без валидации), cidr (для подсетей).

### D-5: event_type и subject_type — enum

**Решение:** создать enum-типы `security_event_type` и `subject_type`.

**Почему:** enum в Postgres — типобезопасность, нельзя вставить невалидное значение.

**Альтернативы:** text с CHECK constraint (хрупко).

## Risks / Trade-offs

- **[HMAC ключ в env]** → при компрометации ключа можно подделать события. Acceptable: ключ ротируется, событияappend-only.
- **[inet тип]** → требует PostgreSQL (не SQLite). Acceptable: проект использует Postgres.
- **[Append-only на уровне БД]** → триггер усложняет миграцию. Acceptable: можно ограничиться репозиторием (нет методов update/delete).

## Migration Plan

1. Создать миграцию `0004_security_events.py`: enum `security_event_type`, `subject_type`, таблица `security_events`.
2. Создать `src/app/modules/audit/models.py` моделью `SecurityEvent`.
3. Создать `src/app/modules/audit/repository.py` с методом `create()`.
4. Написать unit-тесты (FakeUoW).
5. Проверить: `uv run pytest`, `ruff`, `pyright`, `alembic upgrade head`.

**Rollback:** `alembic downgrade -1` (удалит таблицу и enum), удалить код.