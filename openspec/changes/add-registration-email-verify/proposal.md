# Proposal

## Why

Подтверждение email-OTP — второй шаг многошаговой регистрации в Ex-bank. Без верификации email пользователь не может продолжить регистрацию (шаг 3: телефон). Этот метод проверяет 6-значный OTP-код, переданный в теле запроса, по OTP-записи pre_auth-сессии (identified по cookie `reg_pre_auth`).

## What Changes

- Новый Use Case `VerifyEmailOtpUseCase` в модуле `registration`
- Новый эндпоинт `POST /api/v1/registration/email/verify`
- Логика: извлечение pre_auth из cookie → проверка состояния pre_auth → rate-limit попыток → проверка OTP → обновление pre_auth (step=email_verified)
- Обработка ошибок: неверный код (401), истёкший код (410), исчерпан лимит попыток (429), истёкшая сессия (403), неверный шаг (409)
- Интеграция с модулем `otp` (verify_otp) и `pre_auth` (get_session, step_session)
- Bruno-запрос для ручного тестирования: `ex-bank-api/registration/email-verify.bru`

## Capabilities

### New Capabilities

- `registration/email-verify`: Подтверждение email-OTP для регистрации — второй шаг многошаговой регистрации. Покрывает валидацию OTP-кода, проверку состояния pre_auth, rate-limit попыток, обновление шага регистрации.

### Modified Capabilities

(нет — новая capability)

## Impact

- **Код:** расширение модуля `src/app/modules/registration/` (новый use_case, router endpoint)
- **API:** новый эндпоинт `POST /api/v1/registration/email/verify`
- **Зависимости:** модули `pre_auth` (get_session, step_session), `otp` (verify_otp), `rate_limit` (ip:otp_verify)
- **Документация:** спека `docs/API/registration/email-verify.md` уже написана
- **Out-of-scope:** остальные шаги регистрации (phone, phone/verify, profile) — отдельные changes