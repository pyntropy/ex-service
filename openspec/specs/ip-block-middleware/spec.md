# ip-block-middleware Specification

## Purpose

Middleware `ip_block`: транспортная проверка блокировки IP перед публичными ручками; fail-closed при недоступном Valkey.

## Requirements

### Requirement: Проверка блокировки IP перед публичными ручками

Система SHALL проверять блокировку IP (ключ `block:ip:{identifier}` в Valkey) перед входом в публичные ручки (регистрация, вход). Middleware извлекает IP из запроса (X-Forwarded-For / request.client.host) и вызывает `RateLimitPublicApiProtocol.is_blocked("ip", ip)`.

#### Scenario: IP не заблокирован

- **GIVEN** IP 1.2.3.4 не заблокирован (ключ `block:ip:1.2.3.4` отсутствует в Valkey)
- **WHEN** запрос приходит на публичную ручку (например, `/api/v1/pre-auth/`)
- **THEN** middleware пропускает запрос дальше (router → use case)
- **AND** запрос обрабатывается Normally

#### Scenario: IP заблокирован

- **GIVEN** IP 1.2.3.4 заблокирован (ключ `block:ip:1.2.3.4` существует в Valkey, TTL не истёк)
- **WHEN** запрос приходит на публичную ручку
- **THEN** middleware возвращает 429 (или 403) с сообщением "Доступ с вашего IP временно заблокирован"
- **AND** запрос НЕ проходит дальше (router не вызывается)

#### Scenario: Публичная ручка вне списка проверки

- **GIVEN** запрос приходит на ручку, не входящую в список публичных (например, `/api/v1/health`)
- **WHEN** middleware проверяет path запроса
- **THEN** middleware пропускает запрос без проверки блокировки
- **AND** запрос обрабатывается Normally

### Requirement: Fail-closed при недоступном Valkey

Система SHALL возвращать 503 при недоступном Valkey (fail-closed). Публичные эндпоинты отдают 503 (для банка лучше временно отказать, чем разрешить неограниченный перебор).

#### Scenario: Valkey недоступен при проверке блокировки

- **GIVEN** Valkey недоступен (соединение потеряно)
- **WHEN** middleware вызывает `RateLimitPublicApiProtocol.is_blocked()`
- **THEN** возвращается `Err(ProviderUnavailable)`
- **AND** middleware возвращает 503 с сообщением "Сервис ограничения скорости временно недоступен"

### Requirement: Извлечение IP из запроса

Система SHALL извлекать IP из запроса: сначала X-Forwarded-For (первый IP в списке), затем request.client.host. Если IP не извлечён — запрос пропускается без проверки (не блокируем легитимных пользователей без IP).

#### Scenario: IP из X-Forwarded-For

- **GIVEN** запрос содержит заголовок `X-Forwarded-For: 1.2.3.4, 10.0.0.1`
- **WHEN** middleware извлекает IP
- **THEN** используется IP `1.2.3.4` (первый в списке)

#### Scenario: IP из request.client.host

- **GIVEN** запрос не содержит заголовок X-Forwarded-For
- **WHEN** middleware извлекает IP
- **THEN** используется IP из `request.client.host`

#### Scenario: IP не извлечён

- **GIVEN** запрос не содержит X-Forwarded-For и request.client.host отсутствует
- **WHEN** middleware извлекает IP
- **THEN** запрос пропускается без проверки блокировки
