# Spec Delta

## MODIFIED Requirements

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