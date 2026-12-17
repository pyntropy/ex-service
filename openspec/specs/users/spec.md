# users Specification

## Purpose

Таблица `users` — хранение профиля пользователя ex-service (ФИО, email, телефон, статус, связь с Keycloak).

## Requirements

### Requirement: таблица users содержит профиль пользователя

Таблица `users` SHALL содержать: `id` (UUID v7, PK), `keycloak_user_id` (UUID, UNIQUE, NOT NULL), `email` (citext, UNIQUE, NOT NULL), `phone` (text, NOT NULL, E.164), `last_name` (text, NOT NULL), `first_name` (text, NOT NULL), `middle_name` (text, NULL — отчество), `status` (enum: `pending_verification`, `active`, `blocked`, `deleted`), `created_at`, `updated_at` (таймстемпы).

#### Scenario: Создание пользователя

- **WHEN** создаётся запись в `users` с валидными данными
- **THEN** запись сохраняется с UUID v7, таймстемпами, статусом `pending_verification`
- **AND** ФИО записывается в три колонки `last_name`/`first_name`/`middle_name`

#### Scenario: Уникальность email

- **WHEN** создаётся второй пользователь с тем же email
- **THEN** возникает нарушение UNIQUE constraint (IntegrityError)

#### Scenario: Уникальность keycloak_user_id

- **WHEN** создаётся второй пользователь с тем же `keycloak_user_id`
- **THEN** возникает нарушение UNIQUE constraint

#### Scenario: Телефон обязателен

- **WHEN** создаётся пользователь без `phone`
- **THEN** возникает NOT NULL violation (или ошибка валидации на уровне API)

### Requirement: репозиторий users выполняет CRUD

Репозиторий `users` SHALL предоставлять методы: `create()`, `get_by_email()`, `get_by_keycloak_user_id()`, `get_by_id()`, `update_status()`. Все запросы — через UoW (правило 4).

#### Scenario: create сохраняет пользователя

- **WHEN** вызывается `repository.create(user_dto)` внутри UoW
- **THEN** пользователь сохраняется, commit происходит при `uow.commit()`

#### Scenario: get_by_email находит пользователя

- **WHEN** вызывается `repository.get_by_email("user@example.com")`
- **THEN** возвращается пользователь с этим email или None

#### Scenario: update_status меняет статус

- **WHEN** вызывается `repository.update_status(user_id, "active")`
- **THEN** статус обновляется, `updated_at` меняется
