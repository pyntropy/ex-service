# План реализации: малые итерации (draft.md)

**Дата:** 2026-12-15
**Статус:** план, не ТЗ. Каждый пункт — отдельный OpenSpec change.
**Ветки:** каждый change — своя ветка от `docs`.

---

## Принципы

1. **Vertical slicing** — каждый change = законченная вертикаль (модель → миграция → репозиторий → use_case → router → тесты), а не слой ради слоя.
2. **Таблица = один change** — одна миграция, одна модель, один репозиторий, тесты на CRUD.
3. **Метод = один change** — один эндпоинт + его use_case + тесты (успех + все Err-сценарии).
4. **Порты и адаптеры — в том же change**, где первый потребитель (не отдельная итерация).
5. **После каждого change** — `uv run pytest`, `ruff`, `pyright`, прогон интеграционного сценария.

---

## Порядок change'ов

### Группа 0: фундамент (до draft.md)

| # | Change | Что | Ветка |
|---|--------|-----|-------|
| 0.1 | `add-core-security` | `core/security.py`: `get_current_user` (JWT-валидация Keycloak: подпись, `exp`, `aud`, `iss`; извлечение `sub`/`sid`) + `bind_contextvars(user_id, session_id)`. Тесты: авторизованный/неавторизованный контекст, протечка. **Закрывает отложенные задачи 2.1/2.2 из `deferred-user-id-logging.md`.** | `feat/core-security` |

**Почему первым:** все последующие авторизованные ручки (`/authz/refresh`, `/authz/logout`) зависят от `get_current_user`. Без него они не тестируются.

---

### Группа 1: таблицы БД (по одной миграции)

| # | Change | Таблица | Что | Ветка |
|---|--------|---------|-----|-------|
| 1.1 | `add-users-table` | `users` | Модель + Alembic-миграция (UUID v7, `keycloak_user_id` UNIQUE, `email` UNIQUE, `status` enum, ФИО, телефон). Репозиторий (CRUD). Тесты: создание, поиск по email/keycloak_user_id, уникальность. | `feat/users-table` |
| 1.2 | `add-auth-sessions-table` | `auth_sessions` | Модель + миграция (FK → `users.id`, `keycloak_sid` UNIQUE, `status` enum, `device_info` jsonb, таймстемпы). Репозиторий. Тесты: создание, обновление `last_activity_at`, закрытие (expired/revoked), индексы. | `feat/auth-sessions-table` |
| 1.3 | `add-security-events-table` | `security_events` | Модель + миграция (append-only, `event_type` enum, `subject_type` enum, `ip_address` inet NOT NULL, `subject_hash` bytea, `details` jsonb). Репозиторий (только INSERT). Тесты: запись вердиктов, запрет UPDATE/DELETE. | `feat/security-events-table` |
| 1.4 | `add-outbox-table` | `outbox` | Модель + миграция (transactional outbox: `event_type`, `payload` jsonb, `created_at`, `published_at` NULLABLE; индекс partial `(published_at) WHERE published_at IS NULL`). Репозиторий (INSERT + выборка unpublish-нутых + простановка `published_at`). Тесты: запись в транзакции, выборка, идемпотентная повторная публикация. | `feat/outbox-table` |

**Почему в этом порядке:** `users` — цель FK для `auth_sessions`; `security_events` — независимая, но нужна для rate-limit (группа 3).

---

### Группа 2: Valkey-механизмы (anonymous pre_auth, OTP, rate-limit)

| # | Change | Что | Ветка |
|---|--------|-----|-------|
| 2.1 | `add-pre-auth-module` | Модуль `pre_auth` в `modules/`: `PreAuthPort` (порт), `PreAuthRepository` (Valkey-адаптер), state-машины registration/login, use cases (create, step, complete). Public API: `PreAuthPublicApiProtocol`. Тесты: создание, шаг, истечение, подмена. | `feat/pre-auth-module` |
| 2.2 | `add-otp-service` | Порт `OtpPort` + Valkey-адаптер (генерация, argon2id-хеш, attempts, resend, TTL 5 мин). SMS-канал (mock-адаптер, провайдер — Q16). Тесты: генерация, verify, лимит попыток, resend, истечение. | `feat/otp-service` |
| 2.3 | `add-rate-limit` | Порт `RateLimitPort` + Valkey-адаптер (счётчики `rl:{operation}:{identifier}`, окна, пороги). Блокировки `block:ip`/`block:acct`. Тесты: превышение порога → 429, блокировка, TTL. | `feat/rate-limit` |
| 2.4 | `add-ip-block-middleware` | `core/middleware/ip_block.py`: pure-ASGI middleware проверки `block:ip:{IP}` перед публичными ручками → 429. Fail-closed при недоступном Valkey → 503. Тесты: блокировка, fail-closed. | `feat/ip-block-middleware` |

**Почему в этом порядке:** pre_auth — контейнер для OTP; OTP — зависимость регистрации и входа; rate-limit — защита для всех публичных ручек; middleware — последний слой.

---

### Группа 3: регистрация (5 ручек = 5 change'ов)

| # | Change | Метод | Что | Ветка |
|---|--------|-------|-----|-------|
| 3.1 | `add-registration-email` | `POST /registration/email` | Модуль `registration` (skeleton: router, schemas, errors, public_api). Use case: rate-limit → проверка email в Keycloak → создание pre_auth → email-OTP (Keycloak). User enumeration: всегда `201`. Тесты: успех, занятый email, rate-limit, невалидный email. | `feat/registration-email` |
| 3.2 | `add-registration-email-verify` | `POST /registration/email/verify` | Use case: pre_auth из cookie → OTP verify (Keycloak) → `step=email_verified`. Тесты: успех, неверный код, исчерпан лимит, истёкший pre_auth, неверный шаг. | `feat/registration-email-verify` |
| 3.3 | `add-registration-phone` | `POST /registration/phone` | Use case: rate-limit → проверка телефона в Keycloak → обновление pre_auth → SMS-OTP. Тесты: успех, занятый телефон, rate-limit, невалидный E.164. | `feat/registration-phone` |
| 3.4 | `add-registration-phone-verify` | `POST /registration/phone/verify` | Use case: pre_auth → SMS-OTP verify → `step=phone_verified`. Тесты: как 3.2. | `feat/registration-phone-verify` |
| 3.5 | `add-registration-profile` | `POST /registration/profile` | Use case: валидация ФИО/пароля → создание пользователя в Keycloak (admin API) → транзакция UoW: `INSERT users` + `INSERT auth_sessions` + `INSERT outbox` (`UserRegisteredEvent` — в той же транзакции, публикацию асинхронно обеспечивает outbox-воркер 5.2) → pre_auth `completed` → токены (password grant) → cookie. Компенсация при сбое БД (удаление KC-пользователя). Тесты: успех, слабый пароль, невалидное ФИО, истёкший pre_auth, сбой БД. | `feat/registration-profile` |

**Почему по одной ручке:** каждый метод — законченный сценарий с тестами. `profile` — самый сложный (Keycloak + БД + токены), поэтому последний в группе.

---

### Группа 4: авторизация (4 ручки = 4 change'ов)

| # | Change | Метод | Что | Ветка |
|---|--------|-------|-----|-------|
| 4.1 | `add-authz-login` | `POST /authz/login` | Расширение модуля `authz`: IP-блок → rate-limit → password grant → pre_auth `type=login`, `step=otp_pending` → SMS-OTP. Сессия ex-service ещё не создана. Тесты: успех, неверный пароль, rate-limit, блокировка. | `feat/authz-login` |
| 4.2 | `add-authz-login-verify` | `POST /authz/login/verify` | Use case: pre_auth `type=login` → SMS-OTP verify → `INSERT auth_sessions` (user_id, `keycloak_sid`, device_info) → токены → cookie. Тесты: успех, неверный код, истёкший pre_auth, сбой БД. | `feat/authz-login-verify` |
| 4.3 | `add-authz-refresh` | `POST /authz/refresh` | Use case: cookie `refresh_token` → проверка `auth_sessions.status=active` → refresh grant Keycloak (ротация) → новый refresh/access. Тесты: успех, отозванная сессия, истёкший refresh. | `feat/authz-refresh` |
| 4.4 | `add-authz-logout` | `POST /authz/logout` | Use case: `auth_sessions.status=revoked` → отзыв refresh-токена Keycloak → закрытие сессии по `sid` → очистка cookie. Тесты: успех, повторный logout, отозванная сессия. | `feat/authz-logout` |

**Почему в этом порядке:** login → login/verify (создание сессии) → refresh (обновление) → logout (закрытие). Каждая ручка опирается на предыдущую.

---

### Группа 5: защита и аудит

| # | Change | Что | Ветка |
|---|--------|-----|-------|
| 5.1 | `add-security-events-writer` | Асинхронная запись `security_events` через event bus / Celery: триггеры `ip_blocked`, `account_locked`, `account_unlocked`, `risk_alert`. Тесты: срабатывание порога → вердикт в БД, append-only. | `feat/security-events-writer` |
| 5.2 | `add-outbox-worker` | Outbox-воркер (Celery, Valkey-брокер): забирает unpublish-нутые события из `outbox` → публикация в event bus (at-least-once, `published_at`). Подписчики: `audit/event_handlers.py` (`audit_logs`), security-events-writer. Тесты: событие из транзакции → публикация, повтор при сбое, идемпотентность. | `feat/outbox-worker` |
| 5.3 | `add-admin-unblock` | `POST /admin/unblock`: удаление `block:ip`/`block:acct` из Valkey + запись `ip_unblocked`/`account_unlocked` в `security_events`. Swagger-only. Тесты: снятие блока IP, снятие блока учётки, запись вердикта. | `feat/admin-unblock` |
| 5.4 | `add-session-expiry-job` | Фоновая задача (Celery): закрытие `auth_sessions` с истёкшим таймаутом (`status=expired`). Тесты: истёкшая сессия → expired, активная остаётся. | `feat/session-expiry-job` |

---

### Группа 6: фоновые задачи и инфраструктура

| #   | Change                        | Что                                                                                                                                                                                                                                                   | Ветка                          |
| --- | ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------ |
| 6.1 | `add-async-otp-sending`       | Асинхронная отправка OTP (SMS-шлюз, email-канал Keycloak) через Celery. **Только для боевого SMS-провайдера (Q16, при деплое).** В dev-режиме (`SMS_PROVIDER=mock`) — синхронная отправка нормальна. Тесты: отправка в фоне, retry при сбое. | `feat/async-otp-sending`       |
| 6.2 | `add-keycloak-realm-settings` | Настройка Keycloak realm: SSO Idle 30 мин / Max 24 ч, Refresh Token Rotation On, brute-force detection (5 неудач → 15 мин), password policy (≥12 символов, complexity), service-account клиент, email-OTP провайдер + SMTP. Документ + скрипт/конфиг. | `feat/keycloak-realm-settings` |

**Примечание:** боевой SMS-провайдер (внешний шлюз) **не реализуется в этих итерациях** — только mock-адаптер (Q16). Change `add-async-otp-sending` понадобится при деплое с реальным провайдером (retry, rate-limit провайдера, обработка ошибок шлюза).

---

## Что ещё нужно (перед стартом группы 0)

### Открытые вопросы — РЕШЕНЫ (2026-12-15)

| # | Вопрос | Решение | Блокирует |
|---|--------|---------|-----------|
| Q8 | Гейтинг до верификации анкеты | **Отложен** — ролевая модель решается позже, в этих итерациях не реализуем | не блокирует (вне scope групп 0–6) |
| Q11 | Шифрование ПДн в кеше | **Fernet + ключ из env** (переменная `PRE_AUTH_ENCRYPTION_KEY`, как остальные секреты) | группа 2 (pre-auth-module, OTP) |
| Q12 | Компенсация при сбое KC ≠ Postgres | **Удалить KC-пользователя best-effort + алерт**; если компенсация упала — pre_auth `failed` + лог + ИБ-алерт + ручной разбор | change 3.5 (registration-profile) |
| Q16 | SMS-провайдер | **Mock-адаптер сейчас** (коды в лог/тесты), боевой провайдер отдельным change'ом при деплое | группа 2 (OTP) |

**Итог:** все Q-вопросы закрыты или отложены вне scope — стартуем с группы 0.

### Зависимости (из draft.md §10.4)

- Keycloak realm settings (Q6.2) — до интеграционных тестов группы 3/4.
- Valkey и Celery-брокер — уже в docker-compose (готово).
- SMS-шлюз — выбрать провайдера (Q16).

### Документация

- Детальные спечи эндпоинтов по шаблону `docs/templates/api.md` — в `docs/API/registration/` и `docs/API/authz/`. Писать **в каждом change** (спека + реализация).
- Обновить `docs/infrastructure/logging.md` §2.3 — отметить, что `user_id` реализован (после группы 0).

---

## Сводная таблица (30 change'ов)

| Группа | Change'ов | Зависимости | Блокируется |
|--------|-----------|-------------|-------------|
| 0 | 1 (core-security) | — | группы 3/4 (авторизованные ручки) |
| 1 | 3 (таблицы) | — | группы 2/3/4 |
| 2 | 4 (Valkey) | Q11, Q16 | группы 3/4 |
| 3 | 5 (регистрация) | группы 0/1/2, Q8 | группа 4 (login/verify использует pre_auth) |
| 4 | 4 (авторизация) | группы 0/1/2/3 | группа 5 (logout revoke'ит сессию) |
| 5 | 3 (защита) | группы 1/2/4 | — |
| 6 | 2 (фон) | группы 2/3/4 | — |

**Итого:** 22 change'а (1 + 3 + 4 + 5 + 4 + 3 + 2).

---

## Список propose-запросов (копипаст)

Каждая строка — один OpenSpec change. Выполнять по порядку групп.

### Группа 0: фундамент
```
openspec new change add-core-security
```

### Группа 1: таблицы БД
```
openspec new change add-users-table
openspec new change add-auth-sessions-table
openspec new change add-security-events-table
openspec new change add-outbox-table
```

### Группа 2: Valkey-механизмы
```
openspec new change add-pre-auth-module
openspec new change add-otp-service
openspec new change add-rate-limit
openspec new change add-ip-block-middleware
```

### Группа 3: регистрация
```
openspec new change add-registration-email
openspec new change add-registration-email-verify
openspec new change add-registration-phone
openspec new change add-registration-phone-verify
openspec new change add-registration-profile
```

### Группа 4: авторизация
```
openspec new change add-authz-login
openspec new change add-authz-login-verify
openspec new change add-authz-refresh
openspec new change add-authz-logout
```

### Группа 5: защита и аудит
```
openspec new change add-security-events-writer
openspec new change add-outbox-worker
openspec new change add-admin-unblock
openspec new change add-session-expiry-job
```

### Группа 6: фоновые задачи и инфраструктура
```
openspec new change add-async-otp-sending
openspec new change add-keycloak-realm-settings
```

---

## Что НЕ в этих итерациях (из draft.md §10.2)

- Верификация анкеты, роли/приглашения в организации.
- Смена/восстановление пароля.
- Прямой Keycloak flow на фронтенде.
- Персистентность анонимного состояния.
- UI админ-ручек (Swagger-only).
- Проверка паролей на компрометацию (HIBP).
- CAPTCHA, honeypot, риск-скоринг (идеи ИБ, §9).

---

## Контрольные точки

1. **После группы 0:** `user_id`/`session_id` в логах (закрывает `deferred-user-id-logging.md`).
2. **После группы 1:** таблицы в БД, миграции применены (включая `outbox` — для transactional outbox).
3. **После группы 2:** Valkey-механизмы готовы (pre_auth, OTP, rate-limit, блокировки).
4. **После группы 3:** полный цикл регистрации работает (email → phone → profile → токены). События пишутся в `outbox`, но не публикуются (воркер 5.2 ещё не сделан) — аудит-записи появятся после группы 5.
5. **После группы 4:** полный цикл входа работает (пароль → OTP → сессия → токены → refresh → logout).
6. **После группы 5:** защита и аудит (IP-блоки, security_events, admin-разблокировка, **outbox-воркер** — события из `outbox` публикуются в event bus, аудит-записи появляются).
7. **После группы 6:** фоновые задачи (истечение сессий, async OTP для боевого провайдера, Keycloak realm).

**Каждая контрольная точка = рабочий сервис с тестами.**