# Design

## Context

Модуль `pre_auth` уже реализует anonymous-сессии (Valkey, TTL 30 мин sliding). OTP привязан к pre_auth: ключ `otp:{pre_auth_id}:{channel}` — один pre_auth может иметь два независимых OTP (email + phone).

Keycloak покрывает email-OTP (Verify Email), но SMS не умеет. Ex-service генерирует OTP самостоятельно: argon2id-хеш, attempts-счётчик, resend, TTL 5 мин (жёсткий).

## Goals / Non-Goals

**Goals:**
- Генерация 6-значного кода, argon2id-хеш, Valkey-хранение.
- Проверка кода (constant-time verify), лимит попыток (5), resend.
- SMS-порт (mock-адаптер сейчас, боевой — отдельный change).
- Публичный API для registration/authz.

**Non-Goals:**
- Email-OTP через Keycloak (отдельный change).
- Боевой SMS-провайдер (Q16).
- Rate-limit на OTP-запросы (change 2.3).

## Decisions

### D-1: Отдельный модуль `otp` или расширение `pre_auth`?

**Решение:** Отдельный модуль `otp` в `modules/`.

**Обоснование:**
- OTP — отдельная bounded context: своя state-машина (active → verified/expired/max_attempts), свой порт (OtpPort), своя логика (argon2id, attempts).
- Pre_auth — контейнер для сессий; OTP — механизм верификации. Разделение упрощает тестирование и эволюцию.
- Потребители (registration, authz) зависят от двух протоколов: PreAuthPublicApiProtocol и OtpPublicApiProtocol.

**Альтернатива:** Расширить pre_auth — отклонено: смешает две ответственности, усложнит state-машины.

### D-2: Хранилище OTP — Valkey (как pre_auth)

**Решение:** Valkey, ключ `otp:{pre_auth_id}:{channel}`, hash-поля: code_hash, attempts, max_attempts, sent_at, expires_at.

**Обоснование:**
- TTL 5 мин — Valkey сам чистит по истечении.
- Hash — атомарная запись всех полей.
- attempts — счётчик в том же hash (инкремент через HINCRBY).

### D-3: Argon2id для хеширования кода

**Решение:** `argon2-cffi` (официальная библиотека), параметр `time_cost=1, memory_cost=65536, parallelism=1` (быстрый, но достаточный для 6-значного кода).

**Обоснование:**
- Argon2id — resistant to GPU/ASIC, стандарт для паролей.
- 6-значный код (10^6 вариантов) — argon2id с time_cost=1 достаточно (перебор 10^6 хешей — секунды на GPU, но attempts-лимит (5) делает это невозможным).

### D-4: SMS-порт — mock-адаптер сейчас

**Решение:** `SmsPort` (Protocol) + `MockSmsAdapter` (лог в Loki, без отправки). Боевой провайдер — отдельный change при деплое.

**Обоснование:**
- Q16 решено: mock сейчас, боевой позже.
- Порт позволяет подменить адаптер без изменения бизнес-логики.

### D-5: Регистрация контракта — composition root (main.py)

**Решение:** `OtpPublicApiProtocol` регистрируется в `ModuleRegistry` через `wire_contracts()` (main.py), как и pre_auth/authz.

**Обоснование:**
- Модуль не может импортировать infrastructure (правило 7 архитектуры).
- Единый паттерн регистрации контрактов.

## Risks / Trade-offs

- **argon2id time_cost=1:** быстрый, но если код станет 8-значным — может не хватить. Риск низкий (6значный код — стандарт для SMS).
- **Mock SMS:** код не доходит до пользователя в dev-окружении. Митигация: лог в Loki + фиктивный код в ответах API для тестов.