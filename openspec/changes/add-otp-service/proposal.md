# Proposal

## Why

Регистрация и вход требуют одноразовых кодов (OTP) для верификации email и телефона. Keycloak покрывает email-канал (встроенный Verify Email), но SMS-канал не умеет — ex-service генерирует OTP самостоятельно, хранит хеш в Valkey, отправляет через SMS-провайдера (сейчас mock, Q16).

Без OTP-сервиса registration и authz не могут верифицировать владение email/телефоном — многошаговые процессы не завершаются.

## What Changes

- Создать порт `OtpPort` и Valkey-адаптер: генерация 6-значного кода, argon2id-хеш, attempts-счётчик, resend, TTL 5 мин (жёсткий, не sliding).
- Создать SMS-порт `SmsPort` и mock-адаптер (Q16: боевой провайдер — отдельный change при деплое).
- Use cases: `send_otp` (генерация + отправка), `verify_otp` (проверка кода, attempts++ при провале), `resend_otp` (перезапись записи, attempts=0).
- Публичный API `OtpPublicApiProtocol` — единая точка доступа для registration и authz.
- Ключи Valkey: `otp:{pre_auth_id}:{channel}` (channel = email/phone), hash-поля: code_hash, attempts, max_attempts, sent_at, expires_at.

## Capabilities

### New Capabilities

- `otp-service`: генерация и проверка одноразовых кодов (SMS-канал) с argon2id-хешем, лимитом попыток, resend и TTL 5 мин.

## Impact

- **Зависимости:** `argon2-cffi` (argon2id-хеш кодов).
- **Конфигурация:** нет новых env (TTL, max_attempts — константы в коде; SMS-провайдер — mock).
- **Модули:** новый модуль `otp` в `modules/` (или расширение `pre_auth` — см. design).
- **Потребители:** registration (email-verify, phone-verify), authz (login-verify).

## Out of Scope

- Email-OTP через Keycloak (отдельный change — интеграция с Keycloak Verify Email).
- Боевой SMS-провайдер (Q16: отдельный change при деплое).
- Rate-limit на OTP-запросы (change 2.3 `add-rate-limit`).