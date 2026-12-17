# Proposal

## Why

На шаге email (`POST /api/v1/registration/email`) cookie `reg_pre_auth` не устанавливается: Use Case `send_email_otp` не возвращает `pre_auth_id` в DTO, роутер не ставит cookie (известный TODO в router.py). Следствие — второй шаг (`email/verify`) отваливается с 403 `flow_expired` (known limitation №3 в `docs/API/registration/profile.md`). Метод регистрации «в рваную цепочку»: шаги 2–5 не работают без cookie.

## What Changes

- `SendEmailOtpUseCase.execute()` возвращает `pre_auth_id` в DTO `RegistrationEmailResponse` (поле `pre_auth_id`)
- Роутер `send_email_otp`: установка cookie `reg_pre_auth` (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/registration) после успеха
- Пользователь с занятым email: cookie не ставится (сессия не создаётся) — ответ 201 без Set-Cookie (user enumeration закрыт)
- Тесты: unit (DTO содержит pre_auth_id), integration (Set-Cookie в ответе)

## Capabilities

### New Capabilities

(нет — изменение существующего поведения)

### Modified Capabilities

- `registration/email`: ответ содержит `pre_auth_id`, Set-Cookie `reg_pre_auth` на шаге email

## Impact

- **Код:** `src/app/modules/registration/schemas.py` (RegistrationEmailResponse), `src/app/modules/registration/use_cases/send_email_otp.py`, `src/app/modules/registration/router.py`
- **Тесты:** `tests/unit/modules/registration/test_send_email_otp_use_case.py`, `tests/integration/test_registration_email.py`
- **Спеки:** `docs/API/registration/email.md` (шаг 5 уже описан — теперь соответствует коду; раздел «Расхождения» в profile.md — пункт 3 закрыт)
- **Out-of-scope:** cookie `login_pre_auth` (модуль authz), изменение state-машины