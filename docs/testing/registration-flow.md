# План тестирования процесса регистрации через Bruno

**Дата:** 2026-12-18
**Для кого:** QA/разработчик, тестирующий процесс регистрации end-to-end через Bruno.

Покрывает 5 шагов регистрации (`docs/API/registration/registration.md`) + вход после
регистрации. Для каждого шага — запрос Bruno, где смотреть HTTP-ответ, Valkey, Postgres
и логи. План написан по «экранам»: запуск системы, happy path (5 экранов), вход,
негативные сценарии, cleanup.

---

## Что важно знать перед тестированием

1. **AUTH_PROVIDER — одна развилка на всё.** При `AUTH_PROVIDER=keycloak` боевые
   Valkey-адаптеры (pre_auth, OTP, rate-limit) и боевой Keycloak для password grant,
   но **KeycloakAdminPort — mock** (`main.py`: email/телефон всегда «свободны»,
   `create_user()` возвращает фиксированный UUID). При `AUTH_PROVIDER=mock` всё
   анонимное состояние (pre_auth, OTP, rate-limit) живёт в памяти процесса —
   **Valkey при этом пустой**, смотреть в нём бессмысленно. Для теста через Bruno
   использовать `AUTH_PROVIDER=keycloak`.
2. **OTP-коды видны только в логах** (`EMAIL_PROVIDER=mock`, `SMS_PROVIDER=mock`):
   mock-адаптеры пишут `email_mock_sent` / `sms_mock_sent` с открытым кодом.
3. **В Postgres на шагах 1–4 не пишется ничего** — только анонимные данные в Valkey.
   Записи в БД появляются один раз, на шаге 5 (profile): `users` + `auth_sessions` + `outbox`.
4. **Outbox-публикация** (`UserRegisteredEvent`) делает отдельный Celery-воркер.
   Без него `outbox.published_at` останется NULL — это не баг, а ожидаемое поведение.
5. **Cookie** `reg_pre_auth` ставится с `Secure` и `Path=/api/v1/registration`.
   Bruno автоматически подхватывает cookie в рамках коллекции и отправляет их дальше —
   вручную их не передавать.

---

## Экран 0. Запуск системы и подготовка

### 0.1. Подготовка `.env`

Скопировать `src/.env.example` → `src/.env`. Проверить/выставить:

| Переменная | Значение | Зачем |
|---|---|---|
| `AUTH_PROVIDER` | `keycloak` | боевой Valkey + Keycloak password grant |
| `EMAIL_PROVIDER` | `mock` | код email-OTP в лог |
| `SMS_PROVIDER` | `mock` | код SMS в лог |
| `EX_DB_URL` | `postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service` | DSN |
| `VALKEY_URL` | `redis://:valkey_dev@localhost:16379/0` | URL Valkey |
| `PRE_AUTH_ENCRYPTION_KEY` | свой Fernet-ключ или дефолт | шифрование ПДн в Valkey |

Генерация Fernet-ключа (опционально):
```bash
cd src && uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 0.2. Инфраструктура

Из корня репозитория:

```bash
docker compose up -d
docker compose ps          # все контейнеры — Up (healthy)
```

Ожидаемые хосты: Postgres `15432`, Keycloak `18080`, Valkey `16379`, Valkey-admin `18081`.

### 0.3. Лог-стек (опционально, нужен для Grafana/LogQL)

```bash
docker compose --profile logging up -d
# Grafana: http://localhost:3000 (admin/admin)
# Loki: http://localhost:3100
```

Без лог-стека логи доступны в терминале uvicorn и в файле `src/logs/app.log`.

### 0.4. Миграции

```bash
cd src
uv run alembic upgrade head
uv run alembic current     # ожидаем head (0006_users_name_columns)
```

### 0.5. Запуск приложения

```bash
cd src
uv sync --group dev
uv run uvicorn app.main:app
```

Проверка живости:

```bash
curl http://localhost:8000/api/v1/health
# → {"status":"ok"}
```

### 0.6. Outbox-воркер (Celery) — отдельный терминал

```bash
cd src
uv run celery -A app.infrastructure.tasks.outbox_worker worker --beat
```

Без воркера регистрация работает полностью, но `outbox.published_at` останется NULL.

### 0.7. Инструменты наблюдателя (открыть заранее)

| Что | Где | Логин/пароль |
|---|---|---|
| Логи приложения | терминал uvicorn / `tail -f src/logs/app.log` | — |
| Grafana | http://localhost:3000 | `admin` / `admin` |
| Valkey admin | http://localhost:18081 | `valkey_dev` |
| psql | `psql postgresql://ex_service:ex_service_dev@localhost:15432/ex_service` | — |
| Keycloak admin | http://localhost:18080 | `admin` / `admin_dev` |

**Подключение к Valkey (параметры):**

| Параметр | Значение |
|---|---|
| Host | `localhost` (с хоста) / `valkey` (внутри docker-сети) |
| Port | `16379` (хост-порт) / `6379` (docker-сеть) |
| Пароль | `valkey_dev` (переменная `VALKEY_PASSWORD` в `.env` / `docker-compose.yml`) |
| DB | `0` |
| Username | **нет** — у Valkey только `requirepass`, аутентификация по паролю (Redis 6+ ACL с юзерами здесь не используется). В `valkey-cli` флага `-u` нет; в URL форма `redis://:пароль@host`. |

**Какой адрес выбирать — зависит от того, откуда подключаешься:**

- **CLI / приложение с хоста** (`valkey-cli`, `ex-service`): `localhost:16379`, пароль `valkey_dev`.
- **Valkey-admin (UI)**: контейнер `ex-valkey-admin` работает **внутри docker-сети**,
  поэтому подключается к Valkey по docker-имени: Host `valkey`, Port `6379`.
  `localhost` из контейнера valkey-admin — это сам контейнер, а не твоя машина,
  так что `localhost:16379` там **не сработает**. В compose у `ex-valkey-admin`
  уже заданы `VALKEY_HOST=valkey`, `VALKEY_PORT=6379`, `VALKEY_PASSWORD=valkey_dev`
  (pre-configured connection — UI подставит их сам).

Через CLI (внутри контейнера — пароль не нужен, снаружи нужен):

```bash
# снаружи контейнера (с паролем):
valkey-cli -h localhost -p 16379 -a valkey_dev ping        # → PONG
valkey-cli -h localhost -p 16379 -a valkey_dev HGETALL pre_auth:<pre_auth_id>

# внутри контейнера (пароль не нужен):
docker compose exec valkey valkey-cli ping                 # → PONG
docker compose exec valkey valkey-cli HGETALL pre_auth:<pre_auth_id>
```

**Примечание:** если `valkey-cli` не установлен, подойдёт любой Redis-совместимый
CLI — команды и протокол идентичны. Например `redis-cli` (из Redis ≥ 6,
`brew install redis`): `redis-cli -h localhost -p 16379 -a valkey_dev ...`.

URL для приложения (`VALKEY_URL` в `.env`): `redis://:valkey_dev@localhost:16379/0`
(пароль встроен в URL; приложение использует `valkey.asyncio.Valkey.from_url`).

Valkey-admin (http://localhost:18081) — форма подключения:

| Поле | Значение |
|---|---|
| Auth type | `password` |
| Host | `valkey` |
| Port | `6379` |
| Database | `0` |
| Username | **`default`** (обязательно ввести явно; пустое поле не годится) |
| Password | `valkey_dev` |
| TLS | выключен (`VALKEY_TLS=false`) |

**Почему username нужно вводить явно:** в compose у контейнера `ex-valkey-admin`
`VALKEY_USERNAME` **не задан** — при пустом username valkey-admin шлёт Valkey
однако `AUTH "" <password>`, а Valkey отвечает `WRONGPASS invalid username-password
pair` (проверено на живом контейнере: `AUTH "" valkey_dev` → WRONGPASS,
`AUTH default valkey_dev` → OK). В ACL Valkey заведён только пользователь
`default` — вводи `default`.

После перезагрузки страницы/в новой вкладке пароль спрашивают заново — браузер не
хранит пароли (фича веб-режима, не баг).

### 0.8. Bruno: коллекция и переменные

Создать коллекцию `ex-service` с base-url `http://localhost:8000` и переменными
Bruno (Environment):

| Переменная | Значение (пример) |
|---|---|
| `base_url` | `http://localhost:8000` |
| `email` | `test.user@example.com` (свободный, уникальный на прогон) |
| `phone` | `+79991234567` |
| `password` | `Str0ngP@ssw0rd!` (≥ 12, цифра + заглавная + строчная + спецсимвол) |

Запросы коллекции (метод + путь):

```
POST {{base_url}}/api/v1/registration/email
POST {{base_url}}/api/v1/registration/email/verify
POST {{base_url}}/api/v1/registration/phone
POST {{base_url}}/api/v1/registration/phone/verify
POST {{base_url}}/api/v1/registration/profile
POST {{base_url}}/api/v1/authz/login
```

**Cookie:** Bruno хранит cookie, полученные от сервера, и подставляет их в следующие
запросы коллекции. Для шагов 2–5 cookie `reg_pre_auth` обязательна — если её нет,
сервер ответит `403 flow_expired`.

**Полезный приём — свой `X-Request-ID`:** добавить в headers каждого запроса Bruno
`X-Request-ID: reg-step1` (и т.д.). Middleware вернёт его в заголовке ответа
`x-request-id` и привяжет к нему все строки логов — так проще искать по шагам.

---

## Экран 1. Шаг 1 — запрос email-OTP

### Запрос

`POST {{base_url}}/api/v1/registration/email`, body:

```json
{ "email": "{{email}}" }
```

Header (опционально): `X-Request-ID: reg-step1`

### Ожидаемый ответ

- **HTTP 201**
- Body: `{ "step": "email_otp_sent" }`
- Headers: `Set-Cookie: reg_pre_auth=<uuid_v7>; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/registration`

### Где смотреть

**Bruno:** вкладка Cookies — появилась cookie `reg_pre_auth`.

**Логи** (терминал uvicorn / `src/logs/app.log` / Grafana Explore):

| Событие | Уровень | Что означает |
|---|---|---|
| `pre_auth_session_created` | info | сессия создана: `pre_auth_id`, `type=registration` |
| `email_mock_sent` | info | mock-адаптер «отправил» код: `email`, `code` (открытый код!) |
| `registration_email_otp_sent` | info | шаг 1 завершён: `pre_auth_id`, `email` |

Взять 6-значный код из строки `email_mock_sent` → записать в переменную Bruno
или держать в буфере для экрана 2.

**Где именно смотреть код (по убыванию удобства):**

1. **Терминал uvicorn** — строка `email_mock_sent` печатается сразу при отправке:
   ```bash
   tail -f src/logs/app.log | grep --line-buffered mock_sent
   ```
2. **Файл логов** — `src/logs/app.log` (APP_ENV=dev пишет и в stdout, и в файл):
   ```bash
   grep '"event": "email_mock_sent"' src/logs/app.log | tail -1
   # → {"email": "***", "code": "741755", "event": "email_mock_sent", ...}
   ```
   Телефон — в `sms_mock_sent` (экран 3): `grep '"event": "sms_mock_sent"' src/logs/app.log | tail -1`.
3. **Valkey, напрямую из хеша OTP** (если лог потерялся): хеш `otp:{pre_auth_id}:email`
   хранит только argon2id-хеш кода (`code_hash`) — **открытый код там не получить**.
   Поэтому единственный источник кода в dev-режиме — лог (`email_mock_sent` / `sms_mock_sent`).
4. **Grafana Explore** (если поднят лог-стек): `{service="ex-service"} | json | event="email_mock_sent"`.

**Важно:** в логе `email`/`phone` замаскированы (`***`), а `code` — открытый (исключение
для mock-адаптеров, чтобы код можно было протестировать вручную). Ищи строку по
`"event": "email_mock_sent"` или по своему `X-Request-ID` (например `reg-step1`),
который ты задал в Bruno.

**Valkey** (Valkey-admin http://localhost:18081 или `valkey-cli`):

```bash
# ключ сессии: pre_auth:{pre_auth_id}, где pre_auth_id = значение cookie reg_pre_auth
HGETALL pre_auth:<pre_auth_id>
# ожидаем: type=registration, step=email, status=active, ip, user_agent, created_at,
# email_enc=<Fernet-шифровyka email>, ttl ~600 (sliding)

# OTP-запись: otp:{pre_auth_id}:email
HGETALL otp:<pre_auth_id>:email
# ожидаем: code_hash (argon2id), attempts=0, max_attempts=5, sent_at, expires_at, ttl ~300

# счётчики rate-limit:
GET rl:email:<identifier>      # identifier — открытый email (dev, без RATE_LIMIT_HMAC_KEY)
                              # или HMAC-SHA256 от email (если ключ задан)
GET rl:ip:flows:<ip>           # ≤ 5
```

**Важно про valkey-admin:** в Key Browser по умолчанию показаны все ключи, но
список большой — отфильтруй по префиксу в строке поиска **«Search keys...»**
(поддержка glob: `* ? [ ]`). Введи `otp:*`, `pre_auth:*`, `rl:*` и нажми Enter.
Если ввести текст без спецсимволов (например `otp`), valkey-admin сам обернёт
его в `*otp*` (поиск по подстроке). Тип ключей OTP/pre_auth — `Hash`, можно
дополнительно выставить фильтр типа `Hash`, чтобы отсеять `celery-*` (string).
И помни: **открытый OTP-код в Valkey не хранится** — там только `code_hash`
(argon2id); код виден в логах (`email_mock_sent` / `sms_mock_sent`).

**Postgres:** ничего не написано. Публичные шаги регистрации — только Valkey.

**Keycloak:** ничего не менялось (проверка занятости email — mock-админка, всегда «свободно»).

### Негатив на этом шаге

| Проверка | Как | Ожидаемо |
|---|---|---|
| Невалидный email | body `{"email": "не-е-мейл"}` | 422 `validation_error` |
| Занятый email | в боевом режиме email занят в Keycloak | 201 без cookie `reg_pre_auth`, в логах `registration_email_taken`. **В текущем MVP KeycloakAdminPort — mock, email всегда «свободен»**, поэтому этот кейс не воспроизводится — проверить на боевом адаптере |
| Rate-limit email | 4-й запрос за час на тот же email | 429 `rate_limited` |
| Rate-limit IP | 6-е создание pre_auth с IP за час | 429 `rate_limited` |

---

## Экран 2. Шаг 2 — подтверждение email-OTP

### Запрос

`POST {{base_url}}/api/v1/registration/email/verify`, body:

```json
{ "code": "<6-значный код из email_mock_sent>" }
```

Header: `X-Request-ID: reg-step2`. Cookie `reg_pre_auth` — из экрана 1 (Bruno подставит сам).

### Ожидаемый ответ

- **HTTP 200**
- Body: `{ "step": "phone" }`

### Где смотреть

**Логи:**

| Событие | Уровень | Что означает |
|---|---|---|
| `registration_email_verified` | info | email подтверждён, `pre_auth_id` |
| `registration_otp_failed` | info | (если код неверный) попытка провалилась |

**Valkey:**

```bash
HGETALL pre_auth:<pre_auth_id>
# ожидаем: step=email_verified, status=active, ttl обновился (~600, sliding).
# Отдельного поля email_verified в hash нет — сам step=email_verified и есть признак.

EXISTS otp:<pre_auth_id>:email
# ожидаем: 0 — ключ OTP удалён после успешной проверки
```

**Postgres:** ничего не написано (шаг 2 — только Valkey).

### Негатив на этом шаге

| Проверка | Как | Ожидаемо |
|---|---|---|
| Неверный код | `{"code": "000000"}` | 401 `invalid_otp`, в `otp:...:email` растёт `attempts`, лог `registration_otp_failed` |
| Истёкший код | подождать > 5 мин после экрана 1 | 410 `otp_expired`, лог `registration_otp_expired` |
| Лимит попыток | 5 неверных кодов подряд | 429 `otp_attempts_exceeded`, лог `registration_otp_attempts_exceeded` |
| Пропуск шага | сразу вызвать экран 3 без экрана 2 | 409 `invalid_step` |
| Нет cookie | отправить запрос без `reg_pre_auth` | 403 `flow_expired` |
| Rate-limit verify | > 10 verify-запросов с IP за час | 429 `rate_limited`, лог `registration_otp_verify_rate_limited` |

---

## Экран 3. Шаг 3 — запрос SMS-OTP на телефон

### Запрос

`POST {{base_url}}/api/v1/registration/phone`, body:

```json
{ "phone": "{{phone}}" }
```

Header: `X-Request-ID: reg-step3`.

### Ожидаемый ответ

- **HTTP 201**
- Body: `{ "step": "phone_otp_sent" }`

### Где смотреть

**Логи:**

| Событие | Уровень | Что означает |
|---|---|---|
| `sms_mock_sent` | info | mock-адаптер «отправил» SMS: `phone`, `code` (открытый код!) |
| `registration_phone_otp_sent` | info | сессия продвинута, OTP отправлен |

Взять код из `sms_mock_sent` для экрана 4.

**Valkey:**

```bash
HGETALL pre_auth:<pre_auth_id>
# ожидаем: step=phone, status=active, phone_enc=<фернет>, ttl обновился

HGETALL otp:<pre_auth_id>:phone
# ожидаем: code_hash, attempts=0, max_attempts=5, ttl ~300

GET rl:phone:<identifier>      # ≤ 3 (HMAC или открытый телефон в dev)
```

**Postgres:** ничего не написано.

### Негатив на этом шаге

| Проверка | Как | Ожидаемо |
|---|---|---|
| Неверный формат E.164 | `{"phone": "89991234567"}` | 422 `validation_error` |
| Занятый телефон | в боевом режиме телефон занят | 201 без SMS, лог `registration_phone_taken`. В MVP с mock-админкой не воспроизводится |
| Неверный шаг | вызвать до подтверждения email | 409 `invalid_step` |
| Нет cookie | без `reg_pre_auth` | 403 `flow_expired` |
| Rate-limit phone | > 3 запросов SMS на телефон за час | 429 `rate_limited`, лог `registration_phone_rate_limited` |
| pre_auth истёк | > 10 мин без активности (sliding TTL) | 403 `flow_expired` |

---

## Экран 4. Шаг 4 — подтверждение SMS-OTP

### Запрос

`POST {{base_url}}/api/v1/registration/phone/verify`, body:

```json
{ "code": "<6-значный код из sms_mock_sent>" }
```

Header: `X-Request-ID: reg-step4`.

### Ожидаемый ответ

- **HTTP 200**
- Body: `{ "step": "profile" }`

### Где смотреть

**Логи:**

| Событие | Уровень | Что означает |
|---|---|---|
| `registration_phone_verified` | info | телефон подтверждён, переход к profile |

**Valkey:**

```bash
HGETALL pre_auth:<pre_auth_id>
# ожидаем: step=phone_verified, status=active, ttl обновился (~600, sliding).
# Отдельного поля phone_verified в hash нет — сам step=phone_verified и есть признак.

EXISTS otp:<pre_auth_id>:phone
# ожидаем: 0 — OTP-ключ удалён
```

**Postgres:** ничего не написано.

### Негатив на этом шаге

| Проверка | Как | Ожидаемо |
|---|---|---|
| Неверный код | `{"code": "000000"}` | 401 `invalid_otp`, attempts++, лог `registration_otp_failed` |
| Истёкший код | > 5 мин | 410 `otp_expired` |
| Лимит попыток | 5 неверных | 429 `otp_attempts_exceeded` |
| Неверный шаг | вызвать до экрана 3 | 409 `invalid_step` |
| Нет cookie | без `reg_pre_auth` | 403 `flow_expired` |
| Rate-limit verify | > 10 verify с IP | 429 `rate_limited` |

---

## Экран 5. Шаг 5 — профиль и пароль (завершение регистрации)

### Запрос

`POST {{base_url}}/api/v1/registration/profile`, body:

```json
{
  "last_name": "Иванов",
  "first_name": "Иван",
  "middle_name": "Иванович",
  "password": "{{password}}",
  "password_confirm": "{{password}}"
}
```

Header: `X-Request-ID: reg-step5`.

### Ожидаемый ответ

- **HTTP 201**
- Body:

```json
{
  "user": {
    "id": "<uuid>",
    "email": "{{email}}",
    "phone": "{{phone}}",
    "last_name": "Иванов",
    "first_name": "Иван",
    "middle_name": "Иванович",
    "status": "pending_verification"
  },
  "access_token": "eyJ...",
  "expires_in": 300
}
```

- Headers: `Set-Cookie: refresh_token=<jwt>; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/authz`

### Где смотреть

**Логи:**

| Событие | Уровень | Что означает |
|---|---|---|
| `registration_completed` | info | успех: `pre_auth_id`, `user_id` |
| `registration_weak_password` | info | (если пароль слабый) `reason=complexity` или `reason=mismatch` |
| `registration_db_failed` | error | (если БД упала) компенсация: удаление пользователя Keycloak |

**Valkey:**

```bash
HGETALL pre_auth:<pre_auth_id>
# ожидаем: status=completed (сессия закрыта)
```

**Postgres — единственные записи за всю регистрацию** (проверить в psql):

```sql
-- 1. Пользователь
SELECT id, email, phone, last_name, first_name, middle_name, status, keycloak_user_id
FROM users WHERE email = 'test.user@example.com';
-- ожидаем: 1 строка, status = pending_verification

-- 2. Сессия
SELECT id, user_id, keycloak_sid, status, device_info, expires_at
FROM auth_sessions
WHERE user_id = (SELECT id FROM users WHERE email = 'test.user@example.com');
-- ожидаем: 1 строка, status = active, device_info содержит user_agent и ip_address,
-- keycloak_sid = sid из access_token

-- 3. Outbox (если запущен Celery-воркер)
SELECT id, event_type, published_at, created_at
FROM outbox ORDER BY created_at DESC LIMIT 5;
-- ожидаем: event_type = UserRegisteredEvent, payload.user_id/email/device_info;
-- published_at заполнен воркером (~OUTBOX_WORKER_INTERVAL=5 сек) или NULL без воркера
```

**Keycloak** (в текущем MVP `AUTH_PROVIDER=keycloak` использует mock-админку
`MockKeycloakAdminAdapter`: `create_user()` возвращает фиксированный UUID,
атрибуты не сохраняются). Проверка в Keycloak Admin UI (`admin/admin_dev`) на этом
шаге малоинформативна — реальная проверка учётки появится с боевым KeycloakAdminAdapter.

### Негатив на этом шаге

| Проверка | Как | Ожидаемо |
|---|---|---|
| Слабый пароль | `password: "123"` | 422 `validation_error` (Pydantic, min_length=12) |
| Без complexity | `password: "passwordpassword"` | 400 `weak_password`, лог `registration_weak_password reason=complexity` |
| Несовпадение | `password_confirm` ≠ `password` | 400 `weak_password`, лог `reason=mismatch` |
| Цифры в ФИО | `last_name: "Иванов1"` | 422 `validation_error` |
| Неверный шаг | вызвать до экрана 4 | 409 `invalid_step`, лог `pre_auth_invalid_step` |
| Нет cookie | без `reg_pre_auth` | 403 `flow_expired` |
| Сессия завершена | повторить profile после успеха | 403 `flow_expired` (`status != active`) |
| Сбой БД | (интеграционный) уронить Postgres на шаге 5 | компенсация: `KeycloakAdminPort.delete_user()` best-effort; при сбое — `pre_auth.status=failed` + лог `registration_db_failed` |

---

## Экран 6. Вход после регистрации (проверка, что учётка живая)

### Запрос

`POST {{base_url}}/api/v1/authz/login`, body:

```json
{ "login": "{{email}}", "password": "{{password}}" }
```

### Ожидаемый ответ

- **HTTP 200**
- Body: `{ "access_token": "...", "token_type": "Bearer", "expires_in": ..., "refresh_token": "..." }`

### Где смотреть

**Логи:**

| Событие | Уровень | Что означает |
|---|---|---|
| `authz_login_succeeded` | info | успешный вход |
| `authz_login_failed` | info | (если неверные данные) неудачная попытка |

**Важно про mock:** при `AUTH_PROVIDER=keycloak` password grant идёт в боевой
Keycloak, но **в текущем MVP KeycloakAdminPort — mock, пользователь в Keycloak не
создаётся**. Реальный вход в Keycloak возможен только с боевым админ-адаптером.
С mock-админкой вход через `authz/login` на созданного пользователя упадёт
(`invalid_credentials`) — это ожидаемое поведение MVP, не баг.

### Негатив

| Проверка | Как | Ожидаемо |
|---|---|---|
| Пустые поля | `{"login": "", "password": ""}` | 422 `validation_error` |
| Неверный пароль | неверный `password` | 401 `invalid_credentials`, лог `authz_login_failed` |

---

## Экран 7. Сквозные проверки (по желанию)

### 7.1. User enumeration закрыт

Занятый email/телефон даёт тот же `201` + `{ "step": ... }`, что и свободный.
Отличие: cookie `reg_pre_auth` не ставится, OTP не отправляется, в логах
`registration_email_taken` / `registration_phone_taken`.
**В текущем MVP не воспроизводится** (KeycloakAdminPort mock — всё «свободно»).

### 7.2. State-машина

Пропуск шага отсевается `409 invalid_step`. Проверить: после экрана 1 сразу вызвать
экран 3 → 409. Порядок строго: email → email/verify → phone → phone/verify → profile.

### 7.3. TTL pre_auth (10 мин sliding)

Оставить сессию без запросов на > 10 мин → следующий шаг даст `403 flow_expired`.
В Valkey: `TTL pre_auth:<id>` → `-2` (ключ истёк).

### 7.4. Rate-limit

| Счётчик | Порог | Окно | Ключ Valkey |
|---|---|---|---|
| email OTP | 3 | 1 час | `rl:email:<identifier>` |
| phone OTP | 3 | 1 час | `rl:phone:<identifier>` |
| pre_auth на IP | 5 | 1 час | `rl:ip:flows:<ip>` |
| verify на IP | 10 | 1 час | `rl:ip:otp_verify:<ip>` |

Без `RATE_LIMIT_HMAC_KEY` identifier в ключах — открытый email/телефон (dev fail-open).
С ключом — HMAC-SHA256 (в Valkey ключи нечитаемы).

### 7.5. Маскирование в логах

В логах не должно быть в открытом виде: ФИО, телефон, email, пароль, токены, DSN.
Исключение — mock-коды OTP (`email_mock_sent` / `sms_mock_sent`) и `pre_auth_id`.
Проверить: grep по `src/logs/app.log` на наличие `{{password}}`, полного email, телефона.

---

## Экран 8. Cleanup после прогона

### Postgres

```sql
-- удалить тестовые данные (осторожно, только тестовые записи)
DELETE FROM auth_sessions WHERE user_id IN (SELECT id FROM users WHERE email = 'test.user@example.com');
DELETE FROM outbox WHERE event_type = 'UserRegisteredEvent';
DELETE FROM users WHERE email = 'test.user@example.com';
```

### Valkey

```bash
# удалить ключи конкретной сессии
DEL pre_auth:<pre_auth_id> otp:<pre_auth_id>:email otp:<pre_auth_id>:phone
# сбросить rate-limit счётчики
DEL rl:email:<identifier> rl:phone:<identifier> rl:ip:flows:<ip> rl:ip:otp_verify:<ip>
# или полностью (dev): FLUSHDB
```

Valkey-admin (http://localhost:18081) — через UI: Keys → найти префикс → Delete.

### Bruno

- Очистить cookie коллекции (Bruno: Cookie Manager → Clear).
- Сбросить переменные `email`/`phone` на новые значения для следующего прогона
  (уникальный email — иначе упрётся в rate-limit `rl:email`).

### Остановка

```bash
# приложение: Ctrl+C (или pkill -f "uvicorn app.main:app")
# Celery-воркер: Ctrl+C
# инфраструктура:
docker compose down                          # контейнеры
docker compose --profile logging down        # лог-стек
docker compose down -v                       # с данными (Volumes) — осторожно
```

---

## Сводная таблица «что и где смотреть»

| Шаг | HTTP | Valkey | Postgres | Логи |
|---|---|---|---|---|
| 1. email OTP | 201 + cookie `reg_pre_auth` | `pre_auth:{id}` step=email; `otp:{id}:email`; `rl:email`, `rl:ip:flows` | — | `email_mock_sent` (код!), `registration_*` |
| 2. email verify | 200 `step=phone` | `pre_auth` step=email_verified; `otp:{id}:email` удалён | — | `registration_email_verified` |
| 3. phone OTP | 201 `step=phone_otp_sent` | `pre_auth` step=phone; `otp:{id}:phone`; `rl:phone` | — | `sms_mock_sent` (код!), `registration_phone_otp_sent` |
| 4. phone verify | 200 `step=profile` | `pre_auth` step=phone_verified; `otp:{id}:phone` удалён | — | `registration_phone_verified` |
| 5. profile | 201 + cookie `refresh_token` | `pre_auth` status=completed | `users` + `auth_sessions` + `outbox` | `registration_completed` |
| 6. login | 200 (в MVP с mock-админкой — не сработает) | — | — | `authz_login_succeeded` / `authz_login_failed` |

---

## Ссылки

- Шаги регистрации — `docs/API/registration/registration.md`
- Запуск сервиса — `docs/admin-guides/startup.md`
- Доступ к БД — `docs/admin-guides/database-access.md`
- Логи — `docs/admin-guides/logs-viewing.md`, `docs/infrastructure/logging.md`
- Архитектура — `instructions/architecture.md`