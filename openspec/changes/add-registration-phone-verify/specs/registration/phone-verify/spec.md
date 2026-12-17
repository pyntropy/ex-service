# Spec Delta

## Purpose

Подтверждение SMS-OTP для регистрации — четвёртый шаг многошаговой регистрации пользователя в Ex-bank. Проверяет 6-значный OTP-код по OTP-записи pre_auth-сессии, обновляет шаг регистрации на `phone_verified`.

## ADDED Requirements

### Requirement: Валидация OTP-кода

Система SHALL валидировать формат OTP-кода в теле запроса перед обработкой. Некорректный формат кода MUST возвращать ошибку `422 validation_error`.

#### Scenario: Корректный OTP-код

- **WHEN** клиент отправляет `POST /api/v1/registration/phone/verify` с телом `{"code": "123456"}`
- **THEN** система принимает код и продолжает обработку

#### Scenario: Некорректный формат кода

- **WHEN** клиент отправляет `POST /api/v1/registration/phone/verify` с телом `{"code": "abc"}`
- **THEN** система возвращает `422` с `error.code = "validation_error"` и деталями про некорректный формат

### Requirement: Извлечение pre_auth из cookie

Система SHALL извлекать `pre_auth_id` из cookie `reg_pre_auth` и находить запись `pre_auth:{pre_auth_id}` в Valkey. Отсутствие cookie или истёкшая сессия MUST возвращать `403 flow_expired`.

#### Scenario: Cookie отсутствует

- **WHEN** клиент отправляет запрос без cookie `reg_pre_auth`
- **THEN** система возвращает `403` с `error.code = "flow_expired"`

#### Scenario: Pre_auth истёк

- **WHEN** cookie содержит `pre_auth_id`, но сессия истекла (TTL 10 мин sliding)
- **THEN** система возвращает `403` с `error.code = "flow_expired"`

### Requirement: Проверка состояния pre_auth

Система SHALL проверять состояние pre_auth-сессии: `status=active` и `step=phone`. Несоответствие MUST возвращать `403 flow_expired` (для status) или `409 invalid_step` (для step).

#### Scenario: Статус не active

- **WHEN** pre_auth имеет `status=completed` или `status=failed`
- **THEN** система возвращает `403` с `error.code = "flow_expired"`

#### Scenario: Неверный шаг

- **WHEN** pre_auth имеет `step=email_verified` (телефон ещё не запрошен)
- **THEN** система возвращает `409` с `error.code = "invalid_step"`

### Requirement: Rate-limit попыток проверки кода

Система SHALL проверять лимит попыток проверки кода с IP: ≤ 10 verify-запросов/час на IP (`ip:otp_verify`). Превышение MUST возвращать `429 rate_limited`.

#### Scenario: Превышен лимит на IP

- **WHEN** клиент с одного IP отправляет 11-й запрос `POST /api/v1/registration/phone/verify` за час
- **THEN** система возвращает `429` с `error.code = "rate_limited"`

### Requirement: Проверка OTP-кода

Система SHALL проверять OTP-запись `otp:{pre_auth_id}:phone` в Valkey: TTL не истёк, `attempts < max_attempts` (5). Неверный код MUST увеличивать `attempts` и возвращать `401 invalid_otp` или `429 otp_attempts_exceeded` (при исчерпании лимита).

#### Scenario: Неверный код

- **WHEN** клиент отправляет неверный OTP-код (attempts < 5)
- **THEN** система увеличивает `attempts` и возвращает `401` с `error.code = "invalid_otp"`

#### Scenario: Исчерпан лимит попыток

- **WHEN** клиент отправляет неверный код при `attempts >= 5`
- **THEN** система возвращает `429` с `error.code = "otp_attempts_exceeded"`

#### Scenario: Код истёк

- **WHEN** OTP-запись истекла (TTL 5 мин жёсткий)
- **THEN** система возвращает `410` с `error.code = "otp_expired"`

### Requirement: Обновление pre_auth при успехе

Система SHALL обновлять pre_auth-сессию при успешной проверке кода: удалить OTP-запись из Valkey, установить `step=phone_verified`, обновить sliding TTL.

#### Scenario: Успешная проверка кода

- **WHEN** клиент отправляет верный OTP-код
- **THEN** система удаляет OTP-запись `otp:{pre_auth_id}:phone`
- **AND** система обновляет pre_auth: `step=phone_verified`, sliding TTL
- **AND** система возвращает `200` с телом `{"step": "profile"}`

### Requirement: Ответ при успехе

Система SHALL возвращать `200 OK` с телом `{"step": "profile"}` при успешной проверке OTP-кода.

#### Scenario: Полный успешный сценарий

- **WHEN** клиент отправляет верный OTP-код, pre_auth активен, step=phone
- **THEN** система возвращает `200` с телом `{"step": "profile"}`
- **AND** OTP-запись удалена из Valkey
- **AND** pre_auth обновлён: `step=phone_verified`