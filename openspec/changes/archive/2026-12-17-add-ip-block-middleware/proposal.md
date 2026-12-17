# Proposal

## Why

Публичные ручки (регистрация, вход) под перебором и ботами должны быть защищены на транспортном уровне: IP-адрес атакующего должен блокироваться ДО входа в бизнес-логику (создание pre_auth, отправка OTP, password grant). Без middleware проверки `block:ip` каждый запрос проходит через весь стек (middleware → router → use case → порт → Valkey), что создаётunnecessary нагрузку и задержки.

Middleware `ip_block` — это тонкая транспортная проверка: извлечь IP → вызвать `RateLimitPublicApiProtocol.is_blocked()` → если заблокирован, вернуть 429/403 и не пропускать запрос дальше. Middleware не знает про бизнес-логику (операции, пороги, окна) — только про блокировку IP.

Fail-closed: Valkey недоступен → 503 (для банка лучше временно отказать, чем разрешить неограниченный перебор, раздел 5.11).

## What Changes

- Создать middleware `IpBlockMiddleware` в `src/app/core/middleware/ip_block.py`: pure-ASGI (не `BaseHTTPMiddleware`), извлекает IP из запроса (X-Forwarded-For / request.client.host), вызывает `RateLimitPublicApiProtocol.is_blocked("ip", ip)`, если `Err(IpBlocked)` → 429, если `Err(ProviderUnavailable)` → 503.
- Регистрация middleware в `main.py`: `app.add_middleware(IpBlockMiddleware)` сразу после создания `app`.
- Публичный API пакета `core/middleware/__init__.py`: реэкспорт `IpBlockMiddleware`.
- Конфигурация: список публичных ручек (path patterns), для которых проверяется блокировка (например, `/api/v1/pre-auth/*`, `/api/v1/authz/*`).

## Capabilities

### New Capabilities

- `ip-block-middleware`: транспортная проверка блокировки IP перед публичными ручками; fail-closed при недоступном Valkey.

## Impact

- **Зависимости:** нет новых (rate_limit уже есть).
- **Конфигурация:** список публичных ручек — константы в коде (или env при необходимости).
- **Модули:** нет изменений (используется существующий `RateLimitPublicApiProtocol`).
- **Потребители:** registration (шаги 1, 3), authz (шаг 1 входа) — их ручки автоматически защищены.

## Out of Scope

- Админ-ручка разблокировки `POST /api/v1/admin/unblock` (отдельный change).
- HMAC-хеши логина/email/телефона (отдельный change).
- Rate-limit счётчики (уже реализованы в модуле `rate_limit`).