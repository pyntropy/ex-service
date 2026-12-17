# Design

## Context

См. proposal.md. Таблица `users` уже создана (миграция 0002). Модуль `identity` существует (`models.py`, `repository.py`). Архитектура: модели в `modules/<module>/models.py`, репозитории в `repository.py` (private), запросы только через UoW.

Решения из draft.md §4.2:
- UUID v7 для PK.
- FK → `users.id` (сессия принадлежит пользователю).
- `keycloak_sid` UNIQUE — связь с Keycloak-сессией (claim `sid` в JWT).
- Статусы: `active`, `expired`, `revoked`.
- `device_info` jsonb: user_agent, ip_address, os, browser, device_type.
- Таймстемпы: created_at, last_activity_at, expires_at (24ч), ended_at (NULL = активна).
- Сессия не удаляется — журнал (soft delete через status + ended_at).

**Порядок колонок:** ID → данные → статус → даты (создано/обновлено/удалено после первичных ключей).

## Goals / Non-Goals

**Goals:**
- Таблица `auth_sessions` с миграцией.
- Модель SQLAlchemy `AuthSession` (расширение `identity/models.py`).
- Репозиторий (CRUD + close_session).
- Unit-тесты (FakeUoW).

**Non-Goals:**
- UI «мои устройства».
- Фоновая задача истечения сессий (группа 5).
- Интеграция с Keycloak (logout/revoke — группа 4).

## Decisions

### D-1: Расширение модуля `identity` (не отдельный модуль)

**Решение:** добавить `AuthSession` в `src/app/modules/identity/models.py`, репозиторий — в `repository.py`.

**Почему:** `auth_sessions` — сущность домена identity (пользовательские сессии). Архитектура: одна таблица — один модуль, но `auth_sessions` тесно связан с `users` (FK), логично держать в одном модуле.

**Альтернативы:** отдельный модуль `sessions/` (лишняя сущность, нарушает связность).

### D-2: Порядок колонок — id → даты → данные → статус

**Решение:** колонки в порядке: `id` → `created_at`, `updated_at`, `ended_at` → `user_id`, `keycloak_sid`, `device_info` → `status` → `last_activity_at`, `expires_at`.

**Почему:** даты сразу после id — удобно при просмотре схемы (создано/обновлено/удалено). Данные и статус после — основная информация.

**Альтернативы:** id → данные → статус → даты (даты в конце — менее удобно).

### D-3: Статусы — enum `auth_session_status`

**Решение:** создать enum-тип `auth_session_status` (`active`, `expired`, `revoked`).

**Почему:** enum в Postgres — типобезопасность, нельзя вставить невалидное значение.

**Альтернативы:** text с CHECK constraint (хрупко).

### D-4: device_info — jsonb

**Решение:** поле `device_info` типа jsonb (user_agent, ip_address, os, browser, device_type).

**Почему:** jsonb — гибкая схема, можно добавлять поля без миграции. Индексы на jsonb возможны (GIN).

**Альтернативы:** отдельные колонки (жёстко, нужно менять схему при добавлении полей).

### D-5: expires_at — 24 часа от created_at

**Решение:** `expires_at` вычисляется как `created_at + INTERVAL '24 hours'` (абсолютный лимит жизни сессии).

**Почему:** draft.md §4.2: «Абсолютный лимит жизни (24 ч)». Keycloak SSO Max 24ч.

**Альтернативы:** вычисление в приложении (дублирование логики).

### D-6: Репозиторий — close_session вместо update_status

**Решение:** метод `close_session(session_id, status)` обновляет `status` и `ended_at` одновременно.

**Почему:** закрытие сессии — это смена статуса + фиксация времени завершения. Один метод атомарно.

**Альтернативы:** два отдельных метода (create/update — неатомарно).

## Risks / Trade-offs

- **[FK на users]** → при удалении пользователя (soft delete) сессии остаются. Acceptable: журнал сессий не удаляется.
- **[jsonb device_info]** → нет типобезопасности на уровне БД. Acceptable: валидация на уровне приложения (Pydantic).
- **[expires_at в БД]** → вычисляется через `created_at + INTERVAL`, нельзя изменить без миграции. Acceptable: 24ч — фиксированное значение из draft.md.

## Migration Plan

1. Создать миграцию `0003_auth_sessions.py`: enum `auth_session_status`, таблица `auth_sessions`.
2. Расширить `src/app/modules/identity/models.py` моделью `AuthSession`.
3. Расширить `src/app/modules/identity/repository.py` методами для сессий.
4. Написать unit-тесты (FakeUoW).
5. Проверить: `uv run pytest`, `ruff`, `pyright`, `alembic upgrade head`.

**Rollback:** `alembic downgrade -1` (удалит таблицу и enum), удалить код.