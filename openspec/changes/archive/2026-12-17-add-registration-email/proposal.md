# Proposal

## Why

Регистрация пользователей — первый шаг жизненного цикла в Ex-bank. Без возможности создать учётную запись сервис не может функционировать. Email-OTP — первый шаг многошаговой регистрации (email → phone → profile), который верифицирует email пользователя и создаёт anonymous pre_auth-сессию для последующих шагов.

## What Changes

- Новый модуль `registration` в `src/app/modules/` (skeleton: router, schemas, errors, public_api)
- Новый эндпоинт `POST /api/v1/registration/email` — первый шаг регистрации
- Логика: rate-limit → проверка email в Keycloak → создание pre_auth → отправка email-OTP
- User enumeration закрыт: занятый email возвращает тот же `201`, что и свободный (факт занятости только в лог)
- Интеграция с Keycloak admin API (проверка существования пользователя)
- Интеграция с Keycloak email-OTP (отправка кода через realm SMTP)
- Зависимость от модуля `pre_auth` (создание anonymous-сессии в Valkey)
- Зависимость от `RateLimitPort` (счётчики в Valkey: ≤ 3 OTP/час на email, ≤ 5 pre_auth/час на IP)

## Capabilities

### New Capabilities

- `registration/email-otp`: Запрос email-OTP для регистрации — первый шаг многошаговой регистрации. Покрывает валидацию email, rate-limit, проверку занятости в Keycloak, создание pre_auth, отправку email-OTP через Keycloak.

### Modified Capabilities

(нет — новые capability)

## Impact

- **Код:** новый модуль `src/app/modules/registration/` (router, schemas, errors, public_api, use_cases/)
- **API:** новый эндпоинт `POST /api/v1/registration/email`
- **Зависимости:** модуль `pre_auth` (change 2.1), `RateLimitPort` (change 2.3), Keycloak admin API + email-OTP
- **Документация:** спека `docs/API/registration/email.md` уже написана
- **Out-of-scope:** остальные шаги регистрации (email/verify, phone, phone/verify, profile) — отдельные changes