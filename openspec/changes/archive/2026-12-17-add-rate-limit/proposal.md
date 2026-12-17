# Proposal

## Why

Публичные ручки (регистрация, вход) под перебором и ботами должны быть защищены от abusе: создание pre_auth, отправка OTP, попытки входа. Без rate-limit атакующий может неограниченно генерировать OTP-запросы, перебирать пароли, флудить созданием сессий.

Rate-limit — это защита ДО записи и дорогих операций (создание pre_auth, отправка OTP, password grant). Valkey — единственное хранилище счётчиков (ephemeral, A8).

## What Changes

- Создать порт `RateLimitPort` и Valkey-адаптер: счётчики `rl:{operation}:{identifier}` (INCR + TTL = окно сброса), пороги, блокировки `block:ip`/`block:acct`.
- Определить операции: `ip:flows` (5/час), `ip:otp` (3/час), `ip:logins` (5/мин), `acct` (10/час), `email` (3/час), `phone` (3/час).
- Методы порта: `check_limit(operation, identifier) -> Result[None, RateLimitError]`, `increment(operation, identifier) -> Result[int, RateLimitError]`, `block(scope, identifier, duration)`, `is_blocked(scope, identifier) -> bool`, `unblock(scope, identifier)`.
- Fail-closed: Valkey недоступен → публичные эндпоинты отдают 503 (для банка лучше временно отказать, чем разрешить неограниченный перебор, раздел 5.11).
- Публичный API `RateLimitPublicApiProtocol` — единая точка доступа для registration/authz.

## Capabilities

### New Capabilities

- `rate-limit`: счётчики rate-limit в Valkey (INCR + TTL), пороги, блокировки IP/учёток, fail-closed при недоступном Valkey.

## Impact

- **Зависимости:** нет новых (valkey уже есть).
- **Конфигурация:** пороги и окна — константы в коде (или env при необходимости).
- **Модули:** новый модуль `rate_limit` в `modules/` (или расширение существующих — см. design).
- **Потребители:** registration (шаги 1, 3), authz (шаг 1 входа), middleware `ip_block` (change 2.4).

## Out of Scope

- Middleware проверки `block:ip` перед публичными ручками (change 2.4 `add-ip-block-middleware`).
- Админ-ручка разблокировки `POST /api/v1/admin/unblock` (отдельный change).
- HMAC-хеши логина/email/телефона (отдельный change — сейчас передаём identifier как есть).