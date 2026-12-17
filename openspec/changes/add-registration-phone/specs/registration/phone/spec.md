# Spec Delta

## Purpose

Запрос SMS-OTP на телефон для регистрации — третий шаг многошаговой регистрации пользователя в Ex-bank. Проверяет телефон в Keycloak, обновляет pre_auth-сессию (step=phone) и отправляет SMS-OTP.

## ADDED Requirements

### Requirement: Валидация телефона

Система SHALL валидировать формат телефона в теле запроса перед обработкой. Некорректный формат E.164 MUST возвращать ошибку `422 validation_error`.

#### Scenario: Корректный телефон

- **WHEN** клиент отправляет `POST /api/v1/registration/phone` с телом `{"phone": "+79991234567"}`
- **THEN** система принимает телефон и продолжает обработку

#### Scenario: Некорректный формат телефона

- **WHEN** клиент отправляет `POST /api/v1/registration/phone` с телом `{"phone": "89991234567"}`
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

Система SHALL проверять состояние pre_auth-сессии: `status=active` и `step=email_verified`. Несоответствие MUST возвращать `403 flow_expired` (для status) или `409 invalid_step` (для step).

#### Scenario: Статус не active

- **WHEN** pre_auth имеет `status=completed` или `status=failed`
- **THEN** система возвращает `403` с `error.code = "flow_expired"`

#### Scenario: Неверный шаг

- **WHEN** pre_auth имеет `step=email` (email ещё не подтверждён)
- **THEN** система возвращает `409` с `error.code = "invalid_step"`

### Requirement: Rate-limit SMS-запросов на телефон

Система SHALL проверять лимит SMS-запросов на телефон: ≤ 3 OTP-запросов/час на телефон (по `HMAC_PHONE`). Превышение MUST возвращать `429 rate_limited`.

#### Scenario: Превышен лимит на телефон

- **WHEN** клиент отправляет 4-й запрос `POST /api/v1/registration/phone` на один телефон за час
- **THEN** система возвращает `429` с `error.code = "rate_limited"`

### Requirement: Проверка занятости телефона в Keycloak

Система SHALL проверять существование пользователя с данным телефоном в Keycloak. User enumeration закрыт: занятый телефон MUST возвращать тот же ответ, что и свободный (`201`), факт занятости логируется для ИБ-аналитики.

#### Scenario: Телефон свободен

- **WHEN** Keycloak не возвращает пользователя с данным телефоном
- **THEN** система обновляет pre_auth и отправляет SMS-OTP
- **AND** система возвращает `201` с телом `{"step": "phone_otp_sent"}`

#### Scenario: Телефон занят

- **WHEN** Keycloak возвращает пользователя с данным телефоном
- **THEN** система НЕ отправляет SMS
- **AND** система логирует событие `registration_phone_taken`
- **AND** система возвращает `201` с телом `{"step": "phone_otp_sent"}` (тот же ответ, что и при успехе)

### Requirement: Обновление pre_auth

Система SHALL обновлять pre_auth-сессию при свободном телефоне: `phone_enc` (Fernet-шифрование), `step=phone`, sliding TTL.

#### Scenario: Обновление pre_auth при свободном телефоне

- **WHEN** телефон свободен
- **THEN** система вызывает `PreAuthPublicApiProtocol.step_session(pre_auth_id, step="phone", phone=phone)`
- **AND** система обновляет `phone_enc` и sliding TTL

### Requirement: Отправка SMS-OTP

Система SHALL отправлять SMS-OTP через `OtpPort.send_otp(pre_auth_id, channel="phone")`, который делегирует в `SmsPort.send_sms(phone, code)`. Выбор адаптера (mock/provider) — через `config.py` (env-переменная `SMS_PROVIDER`).

#### Scenario: Отправка SMS-OTP

- **WHEN** телефон свободен и pre_auth обновлён
- **THEN** система вызывает `OtpPort.send_otp(pre_auth_id, channel="phone")`
- **AND** система возвращает `201` с телом `{"step": "phone_otp_sent"}`

### Requirement: Ответ при успехе

Система SHALL возвращать `201 Created` с телом `{"step": "phone_otp_sent"}` при успешном запросе SMS-OTP.

#### Scenario: Полный успешный сценарий

- **WHEN** клиент отправляет валидный телефон, pre_auth активен, step=email_verified, телефон свободен
- **THEN** система возвращает `201` с телом `{"step": "phone_otp_sent"}`
- **AND** pre_auth обновлён: `step=phone`, `phone_enc`
- **AND** SMS-OTP отправлен