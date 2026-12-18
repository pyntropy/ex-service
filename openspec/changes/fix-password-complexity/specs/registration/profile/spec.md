# Spec Delta

## MODIFIED Requirements

### Requirement: Валидация ProfileRequest

Система SHALL валидировать тело запроса `ProfileRequest` Pydantic-моделью до входа в Use Case: `last_name`/`first_name` — только буквы/дефисы/пробелы ≤ 128 символов, `middle_name` — опционально ≤ 128, `password`/`password_confirm` — обязательны (≥ 12 символов). Некорректный формат → `422 validation_error`.

#### Scenario: Корректный запрос

- **WHEN** клиент отправляет `POST /api/v1/registration/profile` с валидным ФИО и паролем
- **THEN** система принимает запрос и продолжает обработку

#### Scenario: Некорректное ФИО

- **WHEN** клиент отправляет `first_name: "Иван123"` (цифры в ФИО)
- **THEN** система возвращает `422` с `error.code = "validation_error"`

#### Scenario: Пароль короче 12 символов

- **WHEN** клиент отправляет `password: "Str0ng!p"` (< 12 символов)
- **THEN** система возвращает `422` с `error.code = "validation_error"`

#### Scenario: Пароль без complexity

- **WHEN** клиент отправляет `password: "alllowercase123"` (нет заглавной буквы и спецсимвола, но ≥ 12 символов)
- **THEN** система возвращает `400` с `error.code = "weak_password"`
- **AND** пользователь Keycloak не создаётся, запись в БД не выполняется

#### Scenario: Пароли не совпадают

- **WHEN** `password != password_confirm`
- **THEN** система возвращает `400` с `error.code = "weak_password"`