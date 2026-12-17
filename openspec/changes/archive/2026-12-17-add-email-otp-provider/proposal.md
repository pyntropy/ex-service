# Proposal

## Why

Email-канал OTP сейчас — заглушка: `SendOtpUseCase`/`ResendOtpUseCase` генерируют код и сохраняют в Valkey, но **ничего не отправляют** (TODO в коде: «email-канал — отдельный change»). SMS-канал работает через `SmsPort` + `MockSmsAdapter`. Требуется единый механизм: `EmailPort` с mock-адаптером (лог кода в Loki, как SMS) и боевым SMTP-адаптером, выбор — через env `EMAIL_PROVIDER=mock/smtp`. Это закрывает known limitation №6 (отправка email-OTP) и позволяет тестировать сразу с реальным Keycloak/SMTP.

## What Changes

- Новый порт `EmailPort` в `src/app/modules/otp/ports.py` (метод `send(email, code)` — сигнатура как у `SmsPort`)
- `MockEmailAdapter` в `src/app/infrastructure/otp/mock_email_adapter.py` — лог кода в Loki (аналог `MockSmsAdapter`)
- `SmtpEmailAdapter` в `src/app/infrastructure/otp/smtp_email_adapter.py` — боевой адаптер через `aiosmtplib`
- `SendOtpUseCase`/`ResendOtpUseCase`: для `channel="email"` отправка через `EmailPort` (раньше — ничего)
- `create_otp_public_api(port, sms, email)` — фабрика принимает email-порт
- Config: `email_provider: Literal["mock", "smtp"] = "mock"`, `smtp_host`, `smtp_port`, `smtp_user`, `smtp_password`, `smtp_from`, `smtp_use_tls`, `smtp_starttls`
- Composition root (`main.py`): выбор адаптера по `EMAIL_PROVIDER` (правило 7: развилка только в main.py)
- `.env.example`: блок `EMAIL_PROVIDER` + SMTP-переменные
- Тесты: unit (MockEmailAdapter, send/resend email-канал, фабрика), интеграционный (email-OTP отправлен через mock-адаптер)

## Capabilities

### New Capabilities

- `otp-service/email-port`: отправка email-OTP через EmailPort с выбором провайдера (mock/smtp) через env

### Modified Capabilities

- `otp-service`: генерация/resend для email-канала теперь отправляет код через EmailPort (раньше — заглушка, только сохранение в Valkey)

## Impact

- **Код:** `src/app/modules/otp/ports.py`, `use_cases/send_otp.py`, `use_cases/resend_otp.py`, `public_api.py`, `src/app/infrastructure/otp/` (новый `mock_email_adapter.py`, `smtp_email_adapter.py`), `src/app/main.py`, `src/app/core/config.py`
- **Зависимости:** `aiosmtplib>=4.0` (async SMTP)
- **Спеки:** `docs/API/registration/email.md` (email-OTP теперь реально отправляется), `openspec/specs/otp-service/spec.md` (синк при архивации)
- **Out-of-scope:** SMS-провайдер (только mock, решение зафиксировано), боевой KeycloakAdminAdapter, resend-rate-limit