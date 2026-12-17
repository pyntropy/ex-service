# Proposal

## Why

Для регистрации пользователей (draft.md §4.1) нужна таблица `users` — хранение профиля пользователя ex-service (ФИО, email, телефон, статус). Таблица будет целью FK для `auth_sessions` (группа 1.2).

Без этой таблицы:
- регистрация невозможна (нкуда сохранять профиль);
- вход не может проверить существование пользователя;
- `auth_sessions` не может ссылаться на пользователя.

## What Changes

- **Alembic-миграция:** создать таблицу `users` (UUID v7 PK, `keycloak_user_id` UNIQUE, `email` UNIQUE NOT NULL, `phone` NOT NULL, `full_name` NOT NULL, `status` enum, таймстемпы).
- **Модель SQLAlchemy:** `src/app/modules/identity/models.py` (или `users/models.py` — решить при имплементации).
- **Репозиторий:** CRUD-операции (create, get_by_email, get_by_keycloak_user_id, update_status).
- **Тесты:** unit (репозиторий с FakeUoW), integration (API + реальная БД).

**Out of scope:** ролевая модель (Q8 отложен), верификация анкеты, шифрование ПДн (отложено).

## Capabilities

- **New:** `users` — таблица пользователей, репозиторий, тесты.

## Impact

- **Affected specs:** `users` (новая).
- **Affected code:** `src/alembic/versions/0002_users.py` (новая), `src/app/modules/identity/models.py` или `users/models.py` (новая), `repository.py` (новый), `tests/` (новые).
- **Зависимости:** UUID v7 (генерация), enum для статуса.