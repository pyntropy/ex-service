# Design

## Context

Модуль `rate_limit` уже реализован: счётчики (INCR + TTL), пороги, блокировки (`block:ip`/`block:acct`). Блокировки хранятся в Valkey под ключом `block:{scope}:{identifier}` (string + TTL). Публичный API `RateLimitPublicApiProtocol` предоставляет метод `is_blocked(scope, identifier) -> Result[bool, RateLimitError]`.

Middleware `ip_block` — это транспортная проверка перед публичными ручками: извлечь IP → вызвать `is_blocked("ip", ip)` → если `Err(IpBlocked)` → 429, если `Err(ProviderUnavailable)` → 503. Middleware не знает про бизнес-логику (операции, пороги, окна) — только про блокировку IP.

## Goals / Non-Goals

**Goals:**
- Pure-ASGI middleware (не `BaseHTTPMiddleware`) — производительность, контроль над потоком.
- Извлечение IP из запроса (X-Forwarded-For / request.client.host).
- Проверка блокировки через `RateLimitPublicApiProtocol.is_blocked()`.
- Fail-closed: Valkey недоступен → 503.
- Список публичных ручек (path patterns) — константы в коде.

**Non-Goals:**
- Админ-ручка разблокировки (отдельный change).
- HMAC-хеши логина/email/телефона (отдельный change).
- Rate-limit счётчики (уже реализованы в модуле `rate_limit`).

## Decisions

### D-1: Pure-ASGI или BaseHTTPMiddleware?

**Решение:** Pure-ASGI (класс с `__init__(app)` и `async __call__(scope, receive, send)`).

**Обоснование:**
- `BaseHTTPMiddleware` создаёт дополнительную задачу на каждый запрос — overhead.
- Pure-ASGI даёт полный контроль над потоком (можно прервать запрос до входа в router).
- Архитектура (правило 12a): middleware — pure-ASGI, по одному классу на файл.

**Альтернатива:** `BaseHTTPMiddleware` — отклонено: overhead, menos контроль.

### D-2: Извлечение IP — X-Forwarded-For или request.client.host?

**Решение:** Сначала X-Forwarded-For (первый IP в списке), затем request.client.host. Если IP не извлечён — запрос пропускается без проверки.

**Обоснование:**
- X-Forwarded-For — стандарт для прокси/load balancer (nginx,traefik).
- request.client.host — fallback для прямых подключений.
- Если IP не извлечён — не блокируем легитимных пользователей (может быть локальный запрос без IP).

**Альтернатива:** Только request.client.host — отклонено: не работает за прокси.

### D-3: Список публичных ручек — константы в коде или env?

**Решение:** Константы в коде (`PUBLIC_PATHS: list[str]`).

**Обоснование:**
- Список стабилен (регистрация, вход) — не меняется часто.
- Вынос в env — over-engineering для начального change.
- При необходимости вынести в конфиг — это отдельный change.

**Альтернатива:** Env — отклонено: over-engineering.

### D-4: Регистрация middleware — main.py или discover_modules()?

**Решение:** Регистрация в `main.py` сразу после создания `app`: `app.add_middleware(IpBlockMiddleware)`.

**Обоснование:**
- Middleware — часть приложения, а не модуль (не bounded context).
- Порядок: последний добавленный — самый внешний (правило 12a).
- Middleware не требует discover_modules() — он не модуль, а транспортный слой.

**Альтернатива:** discover_modules() — отклонено: middleware не модуль.

### D-5: Ошибки — 429 или 403?

**Решение:** 429 (Too Many Requests) для `IpBlocked`, 503 для `ProviderUnavailable`.

**Обоснование:**
- 429 — стандарт для rate-limit (RFC 6585).
- 403 — для "доступ запрещён" (но это не про авторизацию, а про rate-limit).
- 503 — для fail-closed ( Valkey недоступен).

**Альтернатива:** 403 — отклонено: 429 более точен для rate-limit.

## Risks / Trade-offs

- **Потеря блокировки при рестарте Valkey:** приемлемо (A8: ephemeral-состояние и rate-limit; потеря приемлема). Пользователь может momentarily обойти блокировку, но это не критично для банка.
- **Производительность:** middleware добавляет один вызов `is_blocked()` на каждый публичный запрос. Это GET в Valkey (~1 мс) — приемлемо.
- **Ложные срабатывания:** если IP не извлечён (локальный запрос), запрос пропускается. Это правильно: не блокируем легитимных пользователей.