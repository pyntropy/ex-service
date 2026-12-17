# Design

## Context

Rate-limit на email/телефон использует открытые идентификаторы (email/phone как есть) в ключах Valkey `rl:{operation}:{identifier}` — ПДн читаемы в кеше. Спека (`docs/API/registration/email.md` шаг 1, `rate-limit` spec) требует `HMAC_EMAIL`/`HMAC_PHONE`. Additionally лог `registration_email_taken` содержит `email_hash="TODO:hmac"` — заглушка.

## Goals / Non-Goals

**Goals:**
- `hmac_identifier(value, key)` — HMAC-SHA256 от значения (hex), fail-open без ключа
- Use Cases send_email_otp/send_phone_otp передают хеш как identifier
- Лог `registration_email_taken` — реальный HMAC вместо TODO:hmac
- Конфиг `RATE_LIMIT_HMAC_KEY` (env), дефолт None (dev)
- Тесты

**Non-Goals:**
- login_hash в authz (другой flow, нет TODO)
- Изменение порогов/окон rate-limit
- Блокировки acct

## Decisions

### 1. Хелпер `hmac_identifier`

**Решение:** `src/app/core/hashing.py`: `hmac_identifier(value: str, key: str | None) -> str`. С ключом: `hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()`. Без ключа (None/пустая строка): возвращает `value` как есть (fail-open — dev-режим, как сейчас; в prod ключ обязателен).

**Обоснование:** HMAC-SHA256 стандартный; ключ через SecretStr; fail-open не ломает dev ( Valkey-ключи остаются открытыми, но это dev).

### 2. DI через конструктор

**Решение:** Use Cases получают `hmac_key: str | None` в конструкторе (правило 3: DI через конструктор). main.py передаёт `settings.rate_limit_hmac_key`.

**Обоснование:** единый стиль; ключ не глобальный синглтон.

### 3. Лог email_hash

**Решение:** `logger.info("registration_email_taken", email_hash=hmac_identifier(email, key))` — тот же хеш, что и identifier rate-limit (консистентно).

**Обоснование:** лог не содержит открытый email (маскирование ПДн, правило 12).

### 4. Тесты

**Решение:**
- `tests/unit/core/test_hashing.py`: с ключом (hex, длина 64), без ключа (fail-open), разные значения → разные хеши
- `test_send_email_otp_use_case.py`: identifier в CheckLimitInput == hmac от email (при заданном ключе)
- `test_send_phone_otp_use_case.py`: аналогично для phone
- integration: Valkey-ключ не содержит открытый email/phone

**Обоснование:** покрывают новую ветку.

## Risks / Trade-offs

**[Риск] Fail-open без ключа в prod** → **Принято:** в prod ключ задаётся через env (`.env.example` — комментарий «в prod обязателен»); dev-дефолт не ломает существующее поведение.

**[Trade-off] Хеш в логах вместо открытого email** → **Принято:** маскирование ПДн (правило 12); при расследовании — поиск по хешу в Valkey.

**[Риск] HMAC от ключа — один ключ на все операции** → **Принято:** ключ ротации — отдельная задача (env-rotate); на MVP один ключ достаточен.