# Proposal

## Why

Четвёртый шаг многошаговой регистрации в Ex-bank — подтверждение SMS-OTP. Без этого шага пользователь не может завершить регистрацию (шаг 5: profile). Метод проверяет 6-значный SMS-OTP-код по OTP-записи pre_auth-сессии и обновляет шаг регистрации на `phone_verified`.

## What Changes

- Новый Use Case `VerifyPhoneOtpUseCase` в модуле `registration`
- Новый эндпоинт `POST /api/v1/registration/phone/verify`
- Логика: извлечение pre_auth из cookie → проверка состояния (step=phone) → rate-limit → проверка OTP → обновление pre_auth (step=phone_verified)
- Обработка ошибок: неверный код (401), истёкший код (410), исчерпан лимит попыток (429), истёкшая сессия (403), неверный шаг (409)
- Интеграция с модулями `otp` (verify_otp) и `pre_auth` (get_session, step_session)
- Bruno-запрос для ручного тестирования: `ex-bank-api/registration/phone-verify.bru`

## Capabilities

### New Capabilities

- `registration/phone-verify`: Подтверждение SMS-OTP для регистрации — четвёртый шаг многошаговой регистрации. Покрывает валидацию OTP-кода, проверку состояния pre_auth, rate-limit попыток, обновление шага регистрации.

### Modified Capabilities

(нет — новая capability)

## Impact

- **Код:** расширение модуля `src/app/modules/registration/` (новый use_case, router endpoint)
- **API:** новый эндпоинт `POST /api/v1/registration/phone/verify`
- **Зависимости:** модули `pre_auth` (get_session, step_session), `otp` (verify_otp), `rate_limit` (ip:otp_verify)
- **Документация:** спека `docs/API/registration/phone-verify.md` уже написана
- **Out-of-scope:** остальные шаги регистрации (profile) — отдельные changes