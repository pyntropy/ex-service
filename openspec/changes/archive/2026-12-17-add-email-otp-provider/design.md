# Design

## Context

OTP-модуль уже реализован (change `add-otp-service`): `OtpPort` (Valkey-хранилище), `SmsPort` (mock-адаптер), Use Cases send/verify/resend. Email-канал — заглушка: код генерируется и сохраняется, но не отправляется (TODO в `send_otp.py`). По решению пользователя: сделать как с SMS — переключатель mock/provider, но для email это mock/smtp через SMTP.

Зависимости:
- `SendOtpUseCase`/`ResendOtpUseCase` — отправка через порт по каналу
- `create_otp_public_api` — фабрика в composition root
- `MockSmsAdapter` — образец mock-адаптера (лог в Loki)

## Goals / Non-Goals

**Goals:**
- EmailPort + MockEmailAdapter (лог кода) + SmtpEmailAdapter (боевой SMTP)
- Переключатель `EMAIL_PROVIDER=mock/smtp` через config (правило 7: развилка только в main.py)
- Отправка email-OTP в send_otp/resend_otp (канал email)
- Тесты: unit + интеграционный

**Non-Goals:**
- Боевой SMS-провайдер (решение: только mock)
- Боевой KeycloakAdminAdapter
- Resend-rate-limit

## Decisions

### 1. Порт EmailPort

**Решение:** `EmailPort` в `app/modules/otp/ports.py` — метод `async send(email: str, code: str) -> None`,raises `ProviderUnavailable` при недоступности. Сигнатура зеркалит `SmsPort`.

**Обоснование:** единый контракт для mock/smtp; Use Case не знает про адаптеры.

### 2. Mock-адаптер

**Решение:** `MockEmailAdapter` в `app/infrastructure/otp/mock_email_adapter.py` — логирует `email_mock_sent` (email + код) в Loki, журнал `sent` для тестов. Код в логах открыт — только mock (как `MockSmsAdapter`).

**Обоснование:** симметрия с SMS-моком, отладка без реальной отправки.

### 3. SMTP-адаптер

**Решение:** `SmtpEmailAdapter` через `aiosmtplib` (async). Поля: `smtp_host`, `smtp_port`, `smtp_user`, `smtp_password` (SecretStr), `smtp_from`, `smtp_use_tls`, `smtp_starttls`. Метод `send()` — асинхронная отправка письма (текст: «Ваш код подтверждения: {code}»). При ошибке — `ProviderUnavailable`.

**Обоснование:** async-first (прав architecture); `aiosmtplib` — единственный async SMTP-клиент; SecretStr для пароля.

### 4. Переключатель в config

**Решение:** `email_provider: Literal["mock", "smtp"] = "mock"` в `Settings`. SMTP-поля — опциональные (нужны только при smtp). `.env.example`: блок EMAIL_PROVIDER + SMTP-переменные (закомментированы для smtp).

**Обоснование:** дефолт mock — dev-режим работает сразу; smtp включается явно.

### 5. Use Cases и фабрика

**Решение:** `SendOtpUseCase`/`ResendOtpUseCase` получают третий аргумент `email: EmailPort`. Ветка отправки: `if channel == "phone": sms.send(...)`, `elif channel == "email": email.send(...)`. `create_otp_public_api(port, sms, email)` — обязательный третий аргумент (никаких default-значений: развилка в main.py).

**Обоснование:** явные зависимости (DI через конструктор), нет if/else по типу адаптера в бизнес-коде (правило 7).

### 6. Тесты

**Решение:**
- unit: `test_mock_email_adapter.py` (лог + журнал), обновить `test_send_otp.py`/`test_resend_otp.py`/`test_public_api.py` (email-канал отправляет через mock-адаптер)
- integration: `test_registration_email.py` — email-OTP реально «отправлен» (проверить журнал MockEmailAdapter через monkeypatch или spy)

**Обоснование:** покрывают новую ветку email-канала.

## Risks / Trade-offs

**[Риск] SMTP-адаптер не протестирован в CI (нужен реальный SMTP)** → **Митигация:** unit-тесты через mock-адаптер и fake SMTP-клиент; integration только mock. Боевой SMTP — smoke при деплое.

**[Trade-off] Код email-OTP в логах (mock)** → **Принято:** только mock, как SMS. В smtp-режиме код не логируется.

**[Trade-off] Обязательный третий аргумент фабрики ломает существующие вызовы** → **Принято:** правим все вызовы (main.py + тесты) сразу.