# Proposal

## Why

Rate-limit на email/телефон использует открытые идентификаторы: `rl:email:user@company.ru`, `rl:phone:+79001234567` в Valkey (known limitation №5 в `docs/API/registration/profile.md`). Спека требует `HMAC_EMAIL`/`HMAC_PHONE` — идентификаторы не должны быть читаемыми в Valkey (ПДн в ключах кеша). Также `logger.info("registration_email_taken", email_hash="TODO:hmac")` — заглушка вместо хеша.

## What Changes

- Конфиг: `rate_limit_hmac_key: SecretStr | None = None` (env `RATE_LIMIT_HMAC_KEY`); при None — fail-open: identifier = открытый email/phone (dev-режим, как сейчас)
- `src/app/core/hashing.py`: `hmac_identifier(value, key) -> str` — HMAC-SHA256 hex; если key None → открытый value
- `SendEmailOtpUseCase`: `identifier=hmac_identifier(input.email, key)`; лог `email_hash` — тот же HMAC (вместо TODO:hmac)
- `SendPhoneOtpUseCase`: `identifier=hmac_identifier(input.phone, key)`
- Use Cases получают ключ через конструктор (DI, правило 3) — из `get_settings()` в main.py
- `.env.example`: блок RATE_LIMIT_HMAC_KEY
- Тесты: unit (hmac_identifier: с ключом/без; Use Cases передают хеш), integration (ключ в Valkey не содержит открытый email/phone)

## Capabilities

### New Capabilities

(нет — изменение существующего поведения)

### Modified Capabilities

- `rate-limit`: идентификатор email/phone — HMAC-SHA256 от ключа (fail-open без ключа)
- `registration/email`: rate-limit по HMAC_EMAIL (спека email.md уже требует HMAC_EMAIL)

## Impact

- **Код:** `src/app/core/hashing.py` (новый), `src/app/core/config.py`, `src/app/modules/registration/use_cases/send_email_otp.py`, `send_phone_otp.py`, `src/app/main.py` (передача ключа), `src/.env.example`
- **Тесты:** `tests/unit/core/test_hashing.py` (новый), `tests/unit/modules/registration/test_send_email_otp_use_case.py`, `test_send_phone_otp_use_case.py`, `tests/integration/test_registration_email.py`, `test_registration_phone.py`
- **Спеки:** `docs/API/registration/profile.md` (пункт 5 «Расхождения» закрыт), `openspec/specs/rate-limit/spec.md` (синк при архивации), `openspec/specs/registration/email-otp/spec.md` (синк при архивации)
- **Out-of-scope:** login_hash в authz (отдельный flow), блокировки acct