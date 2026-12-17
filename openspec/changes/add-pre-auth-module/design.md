# Design

## Context

Модуль `pre_auth` — часть подсистемы регистрации и входа, описанной в `docs/draft.md` §2–3. Ключевые ограничения:

- **Анонимное состояние только в кеше (Valkey):** в БД на публичных ручках не пишется ничего (A4/A8 draft.md) — перебор паролей и боты не могут нагрузить Postgres.
- **Valkey уже в инфраструктуре:** docker-compose поднимает `ex-valkey` (порт 16379) и `ex-valkey-admin` (18081). Переменная `VALKEY_URL` уже в конфиге (`docs/admin-guides/startup.md`).
- **Регламент архитектуры** (`.planning/architecture.md`): модуль = bounded context; публичный surface через `public_api.py` + Protocol; приватный (repository, use_cases) — запрет импорта извне (import-linter).
- **Q11 решено (draft.md §8):** шифрование ПДн в кеше — Fernet, ключ из env (`PRE_AUTH_ENCRYPTION_KEY`).

## Goals / Non-Goals

**Goals:**
- Единый механизм anonymous-сессий, переиспользуемый модулями `registration` и `authz`.
- State-машины с защитой от некорректных переходов шагов.
- Ephemeral-хранилище с sliding TTL (30 мин) — Valkey сам чистит по TTL, cleanup-job не нужен.
- Шифрование ПДн (email, телефон) в кеше — Fernet.

**Non-Goals:**
- Use cases регистрации/входа (отдельные changes).
- OTP-сервис (change 2.2).
- Rate-limit и IP-блоки (changes 2.3, 2.4).
- HTTP-эндпоинты (модуль без router.py — внутренняя механика).
- Keycloak-интеграция (email-OTP — в модуле `registration`).
- Персистентность анонимного состояния (draft.md §10.2 — не в этой итерации).

## Decisions

### 1. Модуль в `modules/`, не в `core/`

**Решение:** `src/app/modules/pre_auth/` — отдельный bounded context.

**Обоснование:**
- State-машина с шагами `email_verified`, `phone_verified`, `otp_pending` — это **доменное знание** о регистрации и входе. `core/` по регламенту — фреймворк без домена (config, database, UoW, event_bus — все generic).
- Два потребителя (`registration`, `authz`) — ровно тот кейс, который обосновывает `public_api` + Protocol (регламент §2, §6).
- Альтернатива `core/` скомпрометирует «фреймворк без домена». Альтернатива `shared/` — там только контракты (events, dto), без поведения.
- Прецедент: модуль `audit/` — тоже не бизнес-домен, а инфраструктура аудита; он модуль по регламенту. Разница: `audit` персистентен в Postgres, `pre_auth` — ephemeral в Valkey.

### 2. Valkey-адаптер в `infrastructure/`, не в `modules/pre_auth/`

**Решение:** порт `PreAuthPort` в `modules/pre_auth/ports.py`, адаптер `ValkeyPreAuthAdapter` в `infrastructure/pre_auth/valkey_adapter.py`.

**Обоснование:** регламент §7 — «modules/ не импортирует infrastructure/ напрямую — только через порт, который инжектится в Use Case». Боевой и mock-адаптеры обязательны для каждой внешней системы (Valkey — внешняя система).

**Альтернатива:** адаптер внутри модуля — нарушит правило слоёв (modules → infrastructure).

### 3. Хранение: hash на каждый pre_auth_id

**Решение:** ключ `pre_auth:{pre_auth_id}` — hash со всеми полями (type, step, status, ip, user_agent, created_at, email_enc, phone_enc, login_hash, keycloak_sid).

**Обоснование:** draft.md §2.1 — «Один flow = одна запись в кеше (hash)». Hash позволяет атомарно обновлять шаг и обновлять TTL (`EXPIRE`). UUID v7 — сортируется по времени создания.

**Альтернатива:** несколько ключей (отдельный на step, отдельный на ПДн) — усложнит атомарность и TTL.

### 4. Два cookie вместо одного

**Решение:** `reg_pre_auth` (регистрация) и `login_pre_auth` (вход) — раздельно.

**Обоснование:** draft.md §2.1 — «Две cookie... чтобы регистрация и вход в разных вкладках не перетёрли друг друга». Один браузер → две независимые сессии.

**Альтернатива:** одна cookie с полем `type` — пользователь, открывший регистрацию и вход в разных вкладках, потерял бы одну сессию при создании другой.

### 5. Fernet для шифрования ПДн

**Решение:** `cryptography.fernet.Fernet`, ключ из env `PRE_AUTH_ENCRYPTION_KEY`.

**Обоснование:** Q11 решено (draft.md §8): «Fernet + ключ из env... KMS — не овер-инжиниринг для локальной разработки». Fernet — аутентифицированное шифрование (AES-128-CBC + HMAC), стандартная библиотека `cryptography`.

**Альтернатива:** HMAC-only (без расшифровки) — не подойдёт: на шаге 5 регистрации ex-service должен расшифровать email/телефон для создания пользователя в Keycloak (draft.md §5.6).

### 6. Sliding TTL через EXPIRE на каждое действие

**Решение:** `EXPIRE pre_auth:{id} 1800` вызывается при каждом действии (create, step, complete).

**Обоснование:** draft.md §2.1 — «TTL: 30 минут, sliding — EXPIRE обновляется на каждое действие». Valkey сам чистит по TTL — cleanup-job не нужен (§5.7).

**Альтернатива:** фиксированный TTL без обновления — пользователь, заполнявший форму 25 минут, потерял бы сессию через 5 минут.

### 7. State-машина: валидация переходов в use case

**Решение:** переходы шагов валидируются в use case (`step_pre_auth_session.py`), а не в repository. Repository — только запросы к Valkey.

**Обоснование:** регламент §3 — «Вся бизнес-логика сценария — внутри execute(); repository.py только выполняет запросы». Проверка «текущий шаг → новый шаг допустим» — бизнес-правило state-машины.

## Risks / Trade-offs

**[Риск] Потеря незавершённых сессий при рестарте Valkey** → **Митигация:** приемлемо (A8 draft.md) — пользователь начинает заново; Valkey не должен включать персистентность для этих ключей (ephemeral). Короткие IP-блоки, снятые при рестарте, при новых попытках срабатывают снова.

**[Риск] Компрометация Valkey → утечка зашифрованных ПДн** → **Митигация:** ПДн шифруются Fernet (ключ из env, не в Valkey); атакующий видит только хеши и шифротекст; Valkey только во внутренней сети с AUTH, без RDB/AOF-дампа для этих ключей (draft.md §7.4).

**[Trade-off] Два cookie вместо одного** → усложняет фронтенд (две cookie вместо одной), но обеспечивает независимость процессов в разных вкладках. Альтернатива (одна cookie) нарушит требования draft.md.

**[Trade-off] State-машина в use case, не в repository** → use case длиннее, но соответствует регламенту (бизнес-логика в execute()). Repository остаётся тонким.

## Migration Plan

1. Добавить зависимость `valkey` (или `redis` — Valkey совместим с Redis protocol) и `cryptography` в `src/pyproject.toml`.
2. Создать структуру модуля `src/app/modules/pre_auth/` (ports.py, repository.py, use_cases/, public_api.py, schemas.py, README.md).
3. Реализовать `PreAuthPort` (Protocol) и `ValkeyPreAuthAdapter` (боевой) + `MockPreAuthAdapter` (для тестов).
4. Реализовать use cases: `create_pre_auth_session.py`, `step_pre_auth_session.py`, `complete_pre_auth_session.py`.
5. Зарегистрировать контракт в `ModuleRegistry`: `module_registry.register_contract(PreAuthPublicApiProtocol, instance)`.
6. Добавить forbidden-контракт в `.importlinter` (модуль `pre_auth` не импортируется извне кроме `public_api`).
7. Написать unit-тесты (use cases + FakeValkey + MockPreAuthAdapter).
8. Добавить `PRE_AUTH_ENCRYPTION_KEY` в `.env.example` и `docs/admin-guides/startup.md`.

**Rollback:** модуль новый, не влияет на существующий код — достаточно удалить каталог `modules/pre_auth/` и откатить миграцию (если бы была; здесь её нет — Valkey ephemeral).

## Open Questions

*(нет — все решения приняты в draft.md §8 и регламенте)*