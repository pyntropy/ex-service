# Proposal

## Why

Третий шаг многошаговой регистрации в Ex-bank — запрос SMS-OTP на телефон. Без этого шага пользователь не может завершить регистрацию (шаг 4: phone/verify). Метод проверяет телефон в Keycloak (user enumeration закрыт), обновляет pre_auth-сессию и отправляет SMS-OTP.

## What Changes

- Новый Use Case `SendPhoneOtpUseCase` в модуле `registration`
- Новый эндпоинт `POST /api/v1/registration/phone`
- Логика: извлечение pre_auth из cookie → проверка состояния (step=email_verified) → rate-limit по HMAC_PHONE → проверка телефона в Keycloak → обновление pre_auth → отправка SMS-OTP
- Обработка ошибок: неверный шаг (409), истёкшая сессия (403), rate-limit (429), недоступность сервиса (503)
- User enumeration закрыт: занятый телефон → тот же `201`, что и успех
- Интеграция с модулями `pre_auth` (get_session, step_session), `rate_limit` (phone), `otp` (send_otp)
- Bruno-запрос для ручного тестирования: `ex-bank-api/registration/phone.bru`

## Capabilities

### New Capabilities

- `registration/phone`: Запрос SMS-OTP на телефон для регистрации — третий шаг многошаговой регистрации. Покрывает валидацию телефона, проверку состояния pre_auth, rate-limit, проверку занятости в Keycloak, обновление шага, отправку SMS-OTP.

### Modified Capabilities

(нет — новая capability)

## Impact

- **Код:** расширение модуля `src/app/modules/registration/` (новый use_case, router endpoint)
- **API:** новый эндпоинт `POST /api/v1/registration/phone`
- **Зависимости:** модули `pre_auth` (get_session, step_session), `rate_limit` (phone), `otp` (send_otp), `KeycloakAdminPort` (find_user_by_phone)
- **Документация:** спека `docs/API/registration/phone.md` уже написана
- **Out-of-scope:** остальные шаги регистрации (phone/verify, profile) — отдельные changes