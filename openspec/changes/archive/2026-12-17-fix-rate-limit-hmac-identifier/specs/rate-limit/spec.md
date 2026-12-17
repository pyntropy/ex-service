# Spec Delta

## MODIFIED Requirements

### Requirement: Счётчики rate-limit

Система SHALL хранить счётчики в Valkey под ключом `rl:{operation}:{identifier}` (INCR + TTL = окно сброса). Операции: `ip:flows` (порог 5, окно 1 час), `ip:otp` (порог 3, окно 1 час), `ip:logins` (порог 5, окно 1 мин), `acct` (порог 10, окно 1 час), `email` (порог 3, окно 1 час), `phone` (порог 3, окно 1 час). Идентификатор для операций `email`/`phone` MUST быть HMAC-SHA256 от email/телефона с секретным ключом (`RATE_LIMIT_HMAC_KEY`); при отсутствии ключа (dev) — fail-open: открытый email/phone.

#### Scenario: Успешная проверка лимита

- **GIVEN** счётчик `rl:ip:flows:1.2.3.4` отсутствует (TTL истёк или первый запрос)
- **WHEN** вызван метод check_limit с operation="ip:flows", identifier="1.2.3.4"
- **THEN** возвращается Ok(None) (лимит не превышен)
- **AND** счётчик создаётся при первом increment

#### Scenario: Превышение порога

- **GIVEN** счётчик `rl:ip:flows:1.2.3.4` = 5 (порог достигнут)
- **WHEN** вызван метод check_limit с operation="ip:flows", identifier="1.2.3.4"
- **THEN** возвращается Err(RateLimitExceeded)
- **AND** HTTP-слой маппит в 429 rate_limited

#### Scenario: Increment счётчика

- **GIVEN** счётчик `rl:ip:otp:1.2.3.4` отсутствует
- **WHEN** вызван метод increment с operation="ip:otp", identifier="1.2.3.4"
- **THEN** счётчик создаётся со значением 1
- **AND** устанавливается TTL = окно сброса (1 час для ip:otp)

#### Scenario: Идентификатор email/phone — HMAC

- **GIVEN** задан секретный ключ `RATE_LIMIT_HMAC_KEY`
- **WHEN** вызван rate-limit для operation="email", email="user@company.ru"
- **THEN** identifier = HMAC-SHA256(email) (hex, 64 символа), а не открытый email
- **AND** ключ Valkey не содержит открытый email/телефон