# Модуль rate_limit

Rate-limit: счётчики запросов в Valkey (INCR + TTL = окно сброса), пороги по
операциям, блокировки IP/учёток. Защита публичных ручек (регистрация, вход) от
перебора и ботов ДО записи и дорогих операций (создание pre_auth, отправка
OTP, password grant). Valkey — единственное хранилище (A8: ephemeral-состояние
и rate-limit; потеря при рестарте приемлема). Потребители — модули
`registration`, `authz` и middleware `IpBlockMiddleware` (core/middleware/)
через `RateLimitPublicApiProtocol`.

## Публичная поверхность (можно импортировать извне модуля)

- `public_api.py` — `RateLimitPublicApiProtocol` (5 методов):
  - `check_limit(input) -> Result[None, RateLimitError]` — проверка лимита
    (GET + сравнение с порогом; блокировка IP/учётки → IpBlocked/AccountLocked);
  - `increment(input) -> Result[int, RateLimitError]` — инкремент счётчика
    (INCR + TTL окна сброса);
  - `block(input) -> Result[None, RateLimitError]` — блокировка IP/учётки
    (SET + TTL, причина для аудита);
  - `is_blocked(scope, identifier) -> Result[bool, RateLimitError]` — проверка
    блокировки (GET);
  - `unblock(input) -> Result[None, RateLimitError]` — разблокировка (DEL).
  Контракт регистрируется в `ModuleRegistry` через фабрику
  `create_rate_limit_public_api()` в composition root (`main.py::wire_contracts`):
  модуль не импортирует `infrastructure/` (D-4).
- `schemas.py` — DTO: `RateLimitOperation` (Literal: ip:flows/ip:otp/ip:logins/
  acct/email/phone), `BlockScope` (ip/acct), `CheckLimitInput`, `IncrementInput`,
  `BlockInput`, `UnblockInput`; константы `THRESHOLDS`/`WINDOWS` (пороги и окна
  сброса — в коде, D-3).
- `errors.py` — доменные ошибки: `RateLimitExceeded` (`rate_limited`, 429),
  `IpBlocked` (`ip_blocked`, 429), `AccountLocked` (`account_locked`, 429),
  `ProviderUnavailable` (`rate_limit_provider_unavailable`, 503, fail-closed).

## Логика модуля

- Счётчики: `rl:{operation}:{identifier}` — INCR + EXPIRE (окно сброса).
  Пороги: ip:flows=5/час, ip:otp=3/час, ip:logins=5/мин, acct=10/час,
  email=3/час, phone=3/час (D-3, константы в `schemas.py`).
- Блокировки: `block:{scope}:{identifier}` — SET (значение = причина для
  аудита) + EXPIRE (длительность блока 15–60 мин).
- Fail-closed: ValkeyError из адаптера → `ProviderUnavailable` → HTTP-слой
  маппит в 503 (для банка лучше временно отказать, чем разрешить неограниченный
  перебор, раздел 5.11).
- Проверка блокировки: `check_limit` сначала проверяет `is_blocked` (для
  операций `ip:*` → scope=ip, для `acct` → scope=acct), затем счётчик.

## Зависимости

- Порт `RateLimitPort` (`ports.py`) — хранилище rate-limit (check_limit/
  increment/block/is_blocked/unblock): `infrastructure/rate_limit/
  valkey_adapter.py` (боевой: INCR + EXPIRE, SET + EXPIRE, DEL) и
  `infrastructure/rate_limit/mock_adapter.py` (in-memory, ручной TTL);
  выбор — env `AUTH_PROVIDER` (развилка только в composition root, правило 7).
- `valkey` (официальный клиент Valkey, async) — хранилище счётчиков и
  блокировок; DSN — env `VALKEY_URL`.
- Ядро: `core/result.py` (Result-паттерн), `core/registry.py` (ModuleRegistry).

## Примечания

- Нет `models.py`/`router.py`: rate-limit — ephemeral-состояние (только
  Valkey), не ORM-сущность; HTTP-ручки (проверка лимита перед операцией)
  создаёт потребитель. Отклонение от правила 14 — как у `pre_auth`/`otp`.
- HMAC-хеши логина/email/телефона (для ключей acct/email/phone) — отдельный
  change (сейчас identifier передаётся как есть).
- Middleware `IpBlockMiddleware` (core/middleware/ip_block.py) — транспортная
  проверка блокировки IP перед публичными ручками; вызывает
  `RateLimitPublicApiProtocol.is_blocked("ip", ip)`, если `Err(IpBlocked)` → 429,
  если `Err(ProviderUnavailable)` → 503 (fail-closed). Middleware не знает про
  бизнес-логику (операции, пороги, окна) — только про блокировку IP.