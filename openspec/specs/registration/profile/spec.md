# registration/profile Specification

## Purpose

Завершение регистрации — профиль и пароль: пятый и финальный шаг многошаговой регистрации. Валидация ФИО/пароля, создание пользователя в Keycloak, запись users + auth_sessions + outbox в транзакции UoW, выдача токенов.

## Requirements

### Requirement: Валидация ProfileRequest

Система SHALL валидировать тело запроса `ProfileRequest` Pydantic-моделью до входа в Use Case: `last_name`/`first_name` — только буквы/дефисы/пробелы ≤ 128 символов, `middle_name` — опционально ≤ 128, `password`/`password_confirm` — обязательны (≥ 12 символов). Некорректный формат → `422 validation_error`. Complexity пароля (цифра + заглавная + строчная + спецсимвол) проверяется в Use Case до создания пользователя; провал → `400 weak_password`.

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

### Requirement: Проверка состояния pre_auth

Система SHALL проверять pre_auth-сессию: `status=active` и `step=phone_verified`. Несоответствие → `403 flow_expired` (status) или `409 invalid_step` (step).

#### Scenario: Статус не active

- **WHEN** pre_auth имеет `status=completed`
- **THEN** система возвращает `403` с `error.code = "flow_expired"`

#### Scenario: Неверный шаг

- **WHEN** pre_auth имеет `step=email_verified` (телефон не подтверждён)
- **THEN** система возвращает `409` с `error.code = "invalid_step"`

#### Scenario: Cookie отсутствует

- **WHEN** запрос без cookie `reg_pre_auth`
- **THEN** система возвращает `403` с `error.code = "flow_expired"`

### Requirement: Создание пользователя в Keycloak

Система SHALL создавать пользователя в Keycloak admin API: username=email, firstName, lastName, emailVerified=true, attributes (middle_name, phone, phone_verified), затем установить пароль через credentials PUT.

#### Scenario: Успешное создание

- **WHEN** pre_auth активен, step=phone_verified, валидные ФИО/пароль
- **THEN** система создаёт пользователя в Keycloak и устанавливает пароль

#### Scenario: Keycloak недоступен

- **WHEN** admin API Keycloak недоступен
- **THEN** система возвращает `503` с `error.code = "provider_unavailable"`

### Requirement: Транзакция БД (users + auth_sessions + outbox)

Система SHALL записывать в БД в одной транзакции UoW: `INSERT users` (keycloak_user_id, ФИО, email, phone, status=pending_verification), `INSERT auth_sessions` (user_id, device_info, expires_at, keycloak_sid — claim `sid` из access_token Keycloak, полученного по password grant), `INSERT outbox` (UserRegisteredEvent, published_at=NULL). Событие публикуется только после commit (transactional outbox). Password grant выполняется ДО транзакции БД.

#### Scenario: Успешная транзакция

- **WHEN** пользователь создан в Keycloak и password grant вернул токены
- **THEN** система записывает users + auth_sessions + outbox одной транзакцией
- **AND** auth_sessions.keycloak_sid = claim `sid` из access_token Keycloak
- **AND** UserRegisteredEvent зафиксирован в outbox (published_at=NULL)

#### Scenario: Сбой БД после Keycloak

- **WHEN** транзакция БД упала после создания пользователя в Keycloak
- **THEN** система удаляет пользователя Keycloak (best-effort)
- **AND** при сбое компенсации помечает pre_auth failed
- **AND** возвращает `500 internal_error`

#### Scenario: sid отсутствует в access_token

- **WHEN** password grant вернул токены без claim `sid`
- **THEN** система возвращает `503 provider_unavailable` (fail-closed)
- **AND** запись в БД не выполняется

### Requirement: Выдача токенов и cookie

Система SHALL получить access/refresh токены через password grant (KeycloakPort.authenticate(email, password)) и установить cookie `refresh_token` (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/authz).

#### Scenario: Успешная регистрация

- **WHEN** пользователь создан, БД записана
- **THEN** система получает токены через password grant
- **AND** возвращает `201` с телом `{user: {...}, access_token, expires_in}`
- **AND** устанавливает cookie `refresh_token`

#### Scenario: Password grant упал

- **WHEN** Keycloak отклонил password grant
- **THEN** система возвращает `503` с `error.code = "provider_unavailable"`

### Requirement: Ответ 201 RegistrationProfileResponse

Система SHALL возвращать `201` с телом `{user: {id, email, phone, last_name, first_name, middle_name, status}, access_token, expires_in}`.

#### Scenario: Полный успешный сценарий

- **WHEN** все шаги выполнены успешно
- **THEN** система возвращает `201` с `user.status = "pending_verification"`
- **AND** `access_token` — JWT от Keycloak
- **AND** `expires_in` — время жизни access-токена
