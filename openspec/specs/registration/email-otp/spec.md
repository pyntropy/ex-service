# Spec Delta

## Purpose

Запрос email-OTP для регистрации — первый шаг многошаговой регистрации пользователя в Ex-bank. Валидирует email, создаёт anonymous pre_auth-сессию в Valkey, отправляет email-OTP через Keycloak.

## Requirements

### Requirement: Валидация email

Система SHALL валидировать формат email в теле запроса перед обработкой. Некорректный формат email MUST возвращать ошибку `422 validation_error`.

#### Scenario: Корректный email

- **WHEN** клиент отправляет `POST /api/v1/registration/email` с телом `{"email": "user@company.ru"}`
- **THEN** система принимает email и продолжает обработку

#### Scenario: Некорректный формат email

- **WHEN** клиент отправляет `POST /api/v1/registration/email` с телом `{"email": "invalid-email"}`
- **THEN** система возвращает `422` с `error.code = "validation_error"` и деталями про некорректный формат

### Requirement: Rate-limit на email и IP

Система SHALL проверять rate-limit перед обработкой запроса: ≤ 3 OTP-запросов/час на email (по `HMAC_EMAIL` — HMAC-SHA256 от email с ключом `RATE_LIMIT_HMAC_KEY`) и ≤ 5 pre_auth-созданий/час на IP. Превышение лимита MUST возвращать `429 rate_limited`.

#### Scenario: Превышен лимит на email

- **WHEN** клиент отправляет 4-й запрос `POST /api/v1/registration/email` с одним email за час
- **THEN** система возвращает `429` с `error.code = "rate_limited"`

#### Scenario: Превышен лимит на IP

- **WHEN** клиент с одного IP отправляет 6-й запрос `POST /api/v1/registration/email` за час (разные email)
- **THEN** система возвращает `429` с `error.code = "rate_limited"`

### Requirement: Проверка занятости email в Keycloak

Система SHALL проверять существование пользователя с данным email в Keycloak через admin API. Если email занят, система MUST возвращать тот же ответ `201`, что и при успехе (user enumeration закрыт). Факт занятости MUST логироваться для ИБ-аналитики, но не раскрываться клиенту.

#### Scenario: Email свободен

- **WHEN** клиент отправляет `POST /api/v1/registration/email` с email, которого нет в Keycloak
- **THEN** система создаёт pre_auth и отправляет email-OTP

#### Scenario: Email занят

- **WHEN** клиент отправляет `POST /api/v1/registration/email` с email, который уже есть в Keycloak
- **THEN** система возвращает `201` с телом `{"step": "email_otp_sent"}` (тот же ответ, что и при успехе)
- **AND** система логирует событие `registration_email_taken` (без раскрытия клиенту)

### Requirement: Создание pre_auth-сессии

Система SHALL создавать anonymous pre_auth-сессию в Valkey с параметрами: `type=registration`, `step=email`, `email_enc` (Fernet-шифрование), IP, UA, TTL 10 мин sliding. Система MUST установить cookie `reg_pre_auth` с `pre_auth_id` (UUID v7).

#### Scenario: Успешное создание pre_auth

- **WHEN** email свободен и rate-limit пройден
- **THEN** система создаёт запись `pre_auth:{pre_auth_id}` в Valkey
- **AND** система устанавливает cookie `reg_pre_auth=<uuid_v7>; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/registration`

### Requirement: Отправка email-OTP через Keycloak

Система SHALL отправлять email-OTP через Keycloak (realm SMTP). Если email занят, OTP не отправляется, но ответ тот же (`201`).

#### Scenario: Успешная отправка OTP

- **WHEN** email свободен и pre_auth создан
- **THEN** система вызывает Keycloak для отправки email-OTP
- **AND** система возвращает `201` с телом `{"step": "email_otp_sent"}`

#### Scenario: Keycloak недоступен

- **WHEN** Keycloak или Valkey недоступен при отправке OTP
- **THEN** система возвращает `503 provider_unavailable` (fail-closed)

### Requirement: Ответ при успехе

Система SHALL возвращать `201 Created` с телом `{"step": "email_otp_sent", "pre_auth_id": "<uuid_v7>"}` и cookie `reg_pre_auth` при успешной обработке запроса (email свободен, сессия создана). При занятом email — тело без `pre_auth_id` (null) и без cookie (сессия не создаётся, user enumeration закрыт).

#### Scenario: Полный успешный сценарий

- **WHEN** клиент отправляет валидный email, rate-limit пройден, email свободен
- **THEN** система возвращает `201` с телом `{"step": "email_otp_sent", "pre_auth_id": "<uuid_v7>"}`
- **AND** система устанавливает cookie `reg_pre_auth` (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/registration)
- **AND** email-OTP отправлен через email-порт (mock/smtp)

#### Scenario: Email занят — без cookie

- **WHEN** email уже зарегистрирован (Keycloak)
- **THEN** система возвращает `201` с телом `{"step": "email_otp_sent", "pre_auth_id": null}`
- **AND** cookie `reg_pre_auth` НЕ устанавливается
- **AND** email-OTP НЕ отправляется
