# Tasks

## 1. Порт и адаптеры

- [x] 1.1 Добавить `EmailPort` в `src/app/modules/otp/ports.py` (метод `send(email, code)`, raises ProviderUnavailable) — docstring на русском
- [x] 1.2 Создать `src/app/infrastructure/otp/mock_email_adapter.py` (MockEmailAdapter: лог email_mock_sent + журнал sent) — unit-тест
- [x] 1.3 Добавить `aiosmtplib>=4.0` в `src/pyproject.toml` + `uv sync` — проверить импорт
- [x] 1.4 Создать `src/app/infrastructure/otp/smtp_email_adapter.py` (SmtpEmailAdapter через aiosmtplib, ошибки → ProviderUnavailable) — unit-тест с fake-клиентом

## 2. Config

- [x] 2.1 Добавить в `src/app/core/config.py`: `email_provider: Literal["mock", "smtp"] = "mock"`, `smtp_host`, `smtp_port: int = 587`, `smtp_user`, `smtp_password: SecretStr | None`, `smtp_from`, `smtp_use_tls: bool = True`, `smtp_starttls: bool = False`
- [x] 2.2 Обновить `src/.env.example`: блок EMAIL_PROVIDER + SMTP-переменные (smtp закомментирован)

## 3. Use Cases и фабрика

- [x] 3.1 `SendOtpUseCase`: третий аргумент `email: EmailPort`; ветка `elif channel == "email"` → `email.send(destination, code)`; при ProviderUnavailable → Err(ProviderUnavailable) — обновить unit-тесты
- [x] 3.2 `ResendOtpUseCase`: аналогично — обновить unit-тесты
- [x] 3.3 `create_otp_public_api(port, sms, email)` — обязательный третий аргумент; обновить docstring
- [x] 3.4 Обновить `src/app/main.py`: выбор адаптера по `settings.email_provider` (mock → MockEmailAdapter, smtp → SmtpEmailAdapter(settings)); wiring в create_otp_public_api

## 4. Тесты

- [x] 4.1 Обновить `tests/unit/modules/otp/test_send_otp.py`: email-канал отправляет через MockEmailAdapter (журнал sent)
- [x] 4.2 Обновить `tests/unit/modules/otp/test_resend_otp.py`: email-канал отправляет через MockEmailAdapter
- [x] 4.3 Обновить `tests/unit/modules/otp/test_public_api.py`: фабрика с email-портом; поток email-канала
- [x] 4.4 Интеграционный тест: email-OTP в `/api/v1/registration/email` реально отправляется (spy на MockEmailAdapter в main wiring или проверка журнала)

## 5. Проверка

- [x] 5.1 `uv run pytest tests/ -q` — все проходят
- [x] 5.2 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 5.3 `uv run pyright app/modules/otp/ app/infrastructure/otp/ app/core/config.py app/main.py` — без ошибок