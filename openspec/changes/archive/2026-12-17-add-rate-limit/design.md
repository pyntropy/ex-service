# Design

## Context

Модули `pre_auth` и `otp` уже используют Valkey (hash + TTL). Rate-limit — ещё одинephemeral-механизм в Valkey: счётчики (INCR + TTL) и блокировки (string + TTL). Valkey — единственное хранилище (A8: ephemeral-состояние и rate-limit; потеря приемлема).

Rate-limit проверяется ДО записи и дорогих операций (создание pre_auth, отправка OTP, password grant). Fail-closed: Valkey недоступен → 503 (для банка лучше временно отказать, чем разрешить неограниченный перебор).

## Goals / Non-Goals

**Goals:**
- Счётчики `rl:{operation}:{identifier}` (INCR + TTL), пороги, окна сброса.
- Блокировки `block:ip`/`block:acct` (string + TTL).
- Fail-closed при недоступном Valkey.
- Публичный API для registration/authz/middleware.

**Non-Goals:**
- Middleware проверки `block:ip` перед публичными ручками (change 2.4).
- Админ-ручка разблокировки (отдельный change).
- HMAC-хеши логина/email/телефона (отдельный change — сейчас identifier как есть).

## Decisions

### D-1: Отдельный модуль `rate_limit` или расширение существующих?

**Решение:** Отдельный модуль `rate_limit` в `modules/`.

**Обоснование:**
- Rate-limit — отдельная bounded context: свои ключи Valkey, своя логика (пороги, окна, блокировки), свой порт (RateLimitPort).
- Потребители (registration, authz, middleware) зависят от одного протокола: RateLimitPublicApiProtocol.
- Разделение упрощает тестирование и эволюцию (пороги можно вынести в конфиг без изменения бизнес-логики).

**Альтернатива:** Расширить pre_auth/otp — отклонено: смешает три ответственности (сессии, OTP, rate-limit), усложнит state-машины.

### D-2: Хранилище — Valkey (как pre_auth/otp)

**Решение:** Valkey, ключи `rl:{operation}:{identifier}` (counter) и `block:{scope}:{identifier}` (string).

**Обоснование:**
- TTL = окно сброса — Valkey сам чистит по истечении.
- Counter — INCR атомарен, нет гонок при параллельных запросах.
- String для блокировок — значение = причина (для аудита), TTL = длительность блока.

### D-3: Пороги и окна — константы в коде

**Решение:** Константы в коде модуля (IP_FLOWS_THRESHOLD=5, IP_FLOWS_WINDOW=3600 и т.п.).

**Обоснование:**
- Пороги стабильны (не меняются часто), вынос в env — over-engineering.
- При необходимости вынести в конфиг — это отдельный change.

### D-4: Fail-closed — ProviderUnavailable

**Решение:** ValkeyError из адаптера → Err(ProviderUnavailable) → HTTP-слой маппит в 503.

**Обоснование:**
- Для банка лучше временно отказать, чем разрешить неограниченный перебор (раздел 5.11).
- Единый паттерн с pre_auth/otp (ProviderUnavailable).

### D-5: Регистрация контракта — composition root (main.py)

**Решение:** `RateLimitPublicApiProtocol` регистрируется в `ModuleRegistry` через `wire_contracts()` (main.py), как и pre_auth/authz/otp.

**Обоснование:**
- Модуль не может импортировать infrastructure (правило 7 архитектуры).
- Единый паттерн регистрации контрактов.

## Risks / Trade-offs

- **Потеря счётчиков при рестарте Valkey:** приемлемо (A8: ephemeral-состояние и rate-limit; потеря приемлема). Пользователь может momentarily превысить лимит, но это не критично для банка.
- **Гонки при параллельных запросах:** INCR атомарен в Valkey, гонок нет. Но check_limit + increment — два вызова; между ними может пройти increment другого запроса. Решение: check_limit использует GET (не INCR), increment — отдельный вызов. Либо объединить в один вызов (Lua-скрипт), но это over-engineering для начального change.