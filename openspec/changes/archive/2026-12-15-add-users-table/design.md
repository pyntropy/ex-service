# Design

## Context

См. proposal.md. Текущее состояние: baseline-миграция `0001` (пустая схема). Модуль `identity` или `users` ещё не создан. Архитектура (architecture.md): модели в `modules/<module>/models.py`, репозитории в `repository.py` (private), запросы только через UoW.

Решения из draft.md:
- UUID v7 для PK (временная сортировка, лучше для индексации).
- `keycloak_user_id` — связь с Keycloak (claim `sub`).
- `phone` NOT NULL — телефон обязателен для регистрации.
- Статусы: `pending_verification`, `active`, `blocked`, `deleted` (Q8 отложен — ролевая модель позже).

## Goals / Non-Goals

**Goals:**
- Таблица `users` с миграцией.
- Модель SQLAlchemy (2.0, async).
- Репозиторий (CRUD).
- Unit-тесты (FakeUoW) + integration-тесты (реальная БД).

**Non-Goals:**
- Ролевая модель (Q8 отложен).
- Шифрование ПДн (отложено).
- Верификация анкеты.
- Связь с `auth_sessions` (отдельный change 1.2).

## Decisions

### D-1: Модуль — `identity` (по architecture.md)

**Решение:** создать модуль `src/app/modules/identity/` с `models.py`, `repository.py`.

**Почему:** architecture.md §1 указывает `identity/` как модуль для управления пользователями. `users` — сущность внутри модуля `identity`.

**Альтернативы:** отдельный модуль `users/` (ломает architecture.md).

### D-2: UUID v7 — генерация в приложении

**Решение:** использовать библиотеку `uuid6` (или `uuid-utils`) для генерации UUID v7 в приложении (не в БД).

**Почему:** UUID v7 — временная сортировка (milliseconds + random), лучше для индексов. Postgres 17 не имеет встроенной генерации v7.

**Альтернативы:** UUID v4 (случайный, хуже для индексов), gen_random_uuid() (Postgres 13+, но v4).

### D-3: Статусы — enum в Postgres

**Решение:** создать enum-тип `user_status` (`pending_verification`, `active`, `blocked`, `deleted`).

**Почему:** enum в Postgres — типобезопасность, нельзя вставить невалидное значение.

**Альтернативы:** text с CHECK constraint (хрупко), varchar (без валидации).

### D-4: email — citext (case-insensitive)

**Решение:** использовать тип `citext` для поля `email` (Postgres extension).

**Почему:** email регистронезависим (`User@Example.com` == `user@example.com`).

**Альтернативы:** text + LOWER() в запросах (хрупко), уникальный индекс на LOWER(email) (сложнее).

### D-5: Репозиторий — только запросы, без бизнес-логики

**Решение:** `repository.py` содержит только запросы (create, get_by_email, get_by_id, update_status). Бизнес-логика — в use_case'ах.

**Почему:** architecture.md правило 3: «repository.py только выполняет запросы».

## Risks / Trade-offs

- **[citext extension]** → требует `CREATE EXTENSION citext` в миграции. Acceptable для Postgres 17.
- **[UUID v7 в приложении]** → нужно добавить зависимость `uuid6`. Acceptable.
- **[Нет шифрования ПДн]** → email/phone/full_name в открытом виде. Отложено по решению пользователя.

## Migration Plan

1. Добавить `uuid6` в `pyproject.toml`.
2. Создать миграцию `0002_users.py`: enum `user_status`, таблица `users`.
3. Создать `src/app/modules/identity/models.py` с моделью `User`.
4. Создать `src/app/modules/identity/repository.py` с CRUD.
5. Написать unit-тесты (FakeUoW) + integration-тесты (реальная БД).
6. Проверить: `uv run pytest`, `ruff`, `pyright`, `alembic upgrade head`.

**Rollback:** `alembic downgrade -1` (удалит таблицу и enum), удалить файлы.