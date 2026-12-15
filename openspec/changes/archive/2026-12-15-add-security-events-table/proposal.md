# Proposal

## Why

Для защиты от атак (brute-force, блокировки IP/учёток) нужна таблица `security_events` — append-only журнал вердиктов защиты (draft.md §4.3). Таблица фиксирует решения системы: блокировка IP, блокировка учётки, снятие блокировки, риск-алерты.

Без этой таблицы:
- нельзя审计ировать решения защиты (ИБ не может ответить «почему IP заблокирован»);
- нельзя восстановить историю инцидентов;
- нельзя реализовать admin-разблокировку (группа 5);
- нельзя собрать статистику атак для настройки порогов.

**Append-only:** UPDATE/DELETE запрещены — только INSERT. Это журнал, а не таблица состояния.

## What Changes

- **Alembic-миграция:** создать таблицу `security_events` (UUID v7 PK, `event_type` enum, `subject_type` enum, `subject_hash` bytea, `ip_address` inet NOT NULL, `details` jsonb, `created_at`).
- **Модель SQLAlchemy:** `src/app/modules/audit/models.py` (новый модуль `audit` — по architecture.md §12).
- **Репозиторий:** только INSERT (append-only).
- **Тесты:** unit (репозиторий с FakeUoW), проверка append-only (нет UPDATE/DELETE).

**Out of scope:** асинхронная запись через event bus (группа 5), триггеры блокировок (группа 5), admin-разблокировка (группа 5).

## Capabilities

- **New:** `security_events` — таблица вердиктов защиты, репозиторий (append-only), тесты.

## Impact

- **Affected specs:** `security_events` (новая).
- **Affected code:** `src/alembic/versions/0004_security_events.py` (новая), `src/app/modules/audit/models.py` (новый), `src/app/modules/audit/repository.py` (новый), `tests/` (новые).
- **Зависимости:** UUID v7, enum для event_type/subject_type, inet для IP, bytea для хеша.