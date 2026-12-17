# rate-limit Specification

## Purpose

Rate-limit: счётчики в Valkey (INCR + TTL), пороги по операциям, блокировки IP/учёток, fail-closed при недоступном Valkey.

## Requirements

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

### Requirement: Блокировки IP и учёток

Система SHALL хранить блокировки в Valkey под ключом `block:{scope}:{identifier}` (scope = ip/acct, identifier = IP или HMAC логина). TTL = длительность блока (15–60 мин).

#### Scenario: Блокировка IP

- **GIVEN** IP 1.2.3.4 превысил порог (например, 5 неудачных попыток входа)
- **WHEN** вызван метод block с scope="ip", identifier="1.2.3.4", duration=3600
- **THEN** ключ `block:ip:1.2.3.4` создаётся со значением "reason" и TTL 3600
- **AND** subsequent check_limit для этого IP возвращает Err(IpBlocked)

#### Scenario: Проверка блокировки

- **GIVEN** ключ `block:ip:1.2.3.4` существует (TTL не истёк)
- **WHEN** вызван метод is_blocked с scope="ip", identifier="1.2.3.4"
- **THEN** возвращается True

#### Scenario: Разблокировка

- **GIVEN** ключ `block:ip:1.2.3.4` существует
- **WHEN** вызван метод unblock с scope="ip", identifier="1.2.3.4"
- **THEN** ключ удаляется из Valkey
- **AND** subsequent is_blocked возвращает False

### Requirement: Fail-closed при недоступном Valkey

Система SHALL возвращать Err(ProviderUnavailable) при недоступном Valkey (fail-closed). Публичные эндпоинты отдают 503 (для банка лучше временно отказать, чем разрешить неограниченный перебор).

#### Scenario: Valkey недоступен при check_limit

- **GIVEN** Valkey недоступен (соединение потеряно)
- **WHEN** вызван метод check_limit
- **THEN** возвращается Err(ProviderUnavailable)
- **AND** HTTP-слой маппит в 503

### Requirement: Публичный API

Система SHALL предоставить RateLimitPublicApiProtocol с методами check_limit, increment, block, is_blocked, unblock.

#### Scenario: Регистрация использует API

- **GIVEN** модуль registration
- **WHEN** нужен rate-limit перед созданием pre_auth
- **THEN** вызывается RateLimitPublicApiProtocol.check_limit с operation="ip:flows", identifier=IP
- **AND** ошибки маппятся в HTTP-статусы роутером потребителя
