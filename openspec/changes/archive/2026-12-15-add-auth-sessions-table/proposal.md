# Proposal

## Why

Для управления сессиями пользователей (draft.md §4.2) нужна таблица `auth_sessions` — журнал активных сессий (Keycloak ↔ ex-service). Таблица связывается с `users` через FK, хранит `keycloak_sid` (claim из JWT), статусы (active/expired/revoked), device_info.

Без этой таблицы:
- нельзя отследить активные сессии пользователя;
- нельзя реализовать logout/revoke (отзыв сессии);
- нельзя связать JWT-токен с серверной сессией (гибрид JWT + серверная сессия, draft.md §3.4.2);
- нельзя показать пользователю «мои устройства» (UI).

## What Changes

- **Alembic-миграция:** создать таблицу `auth_sessions` (UUID v7 PK, FK → `users.id`, `keycloak_sid` UNIQUE, `status` enum, `device_info` jsonb, таймстемпы: created_at, last_activity_at, expires_at, ended_at).
- **Модель SQLAlchemy:** `src/app/modules/identity/models.py` (расширение — добавить `AuthSession`).
- **Репозиторий:** CRUD-операции (create, get_by_id, get_by_keycloak_sid, update_last_activity, close_session).
- **Тесты:** unit (репозиторий с FakeUoW).

**Out of scope:** ролевая модель (Q8 отложен), UI «мои устройства», фоновая задача истечения сессий (группа 5).

## Capabilities

- **New:** `auth_sessions` — таблица сессий, репозиторий, тесты.

## Impact

- **Affected specs:** `auth_sessions` (новая).
- **Affected code:** `src/alembic/versions/0003_auth_sessions.py` (новая), `src/app/modules/identity/models.py` (расширение), `repository.py` (расширение), `tests/` (новые).
- **Зависимости:** UUID v7, enum для статуса сессии, FK на `users.id`.