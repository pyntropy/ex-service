# Spec Delta

## MODIFIED Requirements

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