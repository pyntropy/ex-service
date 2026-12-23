# Логирование ex-service — текущее состояние и целевая схема

**Дата:** 2026-12-15
**Статус:** рабочий документ (для разработки и ИБ)
**Область:** только логирование приложения ex-service. Логи Keycloak, Postgres, Valkey — не покрываются.

## Оглавление

- [0. TL;DR](#0-tldr)
- [1. Как это устроено сейчас (код logger.py)](#1-как-это-устроено-сейчас-код-loggerpy)
  - [1.1 Точка инициализации](#11-точка-инициализации)
  - [1.2 Цепочка processors structlog](#12-цепочка-processors-structlog)
  - [1.3 Sink'и (куда пишутся логи)](#13-sinki-куда-пишутся-логи)
  - [1.4 Маскирование ПДн и секретов (LOG-02)](#14-маскирование-пдн-и-секретов-log-02)
  - [1.5 Request-id трассировка (LOG-01/03)](#15-request-id-трассировка-log-0103)
  - [1.6 Что логируется по умолчанию (покрытие — капитальное)](#16-что-логируется-по-умолчанию-покрытие--капитальное)
  - [1.7 Аудит (AGENTS.md §12)](#17-аудит-agentsmd-12)
- [2. Формат лога: обязательные поля](#2-формат-лога-обязательные-поля)
  - [2.1 Базовый формат (текущий)](#21-базовый-формат-текущий)
  - [2.2 Обязательные поля каждого события](#22-обязательные-поля-каждого-события)
  - [2.3 Поля авторизованной зоны (user_id)](#23-поля-авторизованной-зоны-user_id)
  - [2.4 Примеры готовых событий](#24-примеры-готовых-событий)
  - [2.5 Запрещено в логах](#25-запрещено-в-логах)
- [3. Что уже хорошо (не ломать)](#3-что-уже-хорошо-не-ломать)
- [4. Пробелы и риски (для ИБ)](#4-пробелы-и-риски-для-иб)
- [5. Целевая схема: Loki + Grafana](#5-целевая-схема-loki--grafana)
  - [5.1 Поток данных](#51-поток-данных)
  - [5.2 Компоненты](#52-компоненты)
  - [5.3 Метки (labels) в Loki](#53-метки-labels-в-loki)
  - [5.4 Примеры LogQL-запросов](#54-примеры-logql-запросов)
  - [5.5 Алерты (минимальный набор)](#55-алерты-минимальный-набор)
  - [5.6 Retention](#56-retention)
  - [5.7 Доступ (для ИБ)](#57-доступ-для-иб)
- [6. Что нужно сделать в коде](#6-что-нужно-сделать-в-коде)
- [7. docker-compose: как должно быть (НЕ менять сейчас)](#7-docker-compose-как-должно-быть-не-менять-сейчас)
  - [7.1 Сервисы, которые должны появиться](#71-сервисы-которые-должны-появиться)
  - [7.2 Logging driver для ex-service](#72-logging-driver-для-ex-service)
  - [7.3 Secrets](#73-secrets)
- [8. План работ](#8-план-работ)
- [9. Ссылки](#9-ссылки)

---

## 0. TL;DR

- Приложение пишет структурированные логи (structlog, JSON) в stdout + `request_id`-трассировку запросов (pure-ASGI middleware).
- ПДн и секреты маскируются на уровне процессора structlog **до рендеринга**: список полей + regex-fallback по свободному тексту.
- Маскирование происходит **внутри процесса приложения** — значит, в stdout и в логе никогда не должно быть ПДн даже при сбое конфигурации (это единственная точка контроля).
- Формат лога зафиксирован в разделе 2: обязательные поля (`timestamp`, `level`, `event`, `service`, `env`, `request_id`, а в авторизованной зоне — `user_id`). Сейчас из них отсутствуют `service`, `env` и `user_id`.
- Целевая сборка логов: **stdout → Docker logging driver → Loki → Grafana** (+ Alertmanager). В `docker-compose.yml` пока не заведено — раздел 7 описывает, как должно быть, раздел 8 — план работ.
- Разрыв между текущим кодом и целью — минимальный: сервис уже пишет JSON в stdout, не хватает меток, `user_id`-привязки и sidecar-сборки на стороне Docker/Loki.

---

## 1. Как это устроено сейчас (код `src/app/core/logger.py`)

### 1.1 Точка инициализации

`configure_logging(settings)` вызывается в `lifespan()` приложения (`src/app/main.py`), до discovery модулей. Настройки читаются из env:

| Переменная | Значение | Дефолт |
|---|---|---|
| `APP_ENV` | `dev` / `prod` | `dev` |
| `LOG_FORMAT` | `json` / `console` | `json` |

### 1.2 Цепочка processors structlog

Явный список в одном месте (`_build_processors()`), порядок важен:

```
merge_contextvars → add_log_level → TimeStamper(iso, utc) → mask_sensitive → format_exc_info → рендерер
```

1. `merge_contextvars` — подмешивает contextvars в каждое событие (сюда попадает `request_id`).
2. `add_log_level` — поле `level`.
3. `TimeStamper(fmt="iso", utc=True)` — поле `timestamp` в UTC.
4. `mask_sensitive` — маскирование ПДн/секретов (см. 1.4). Стоит **до рендерера**, поэтому рендерер видит только уже замаскированные значения.
5. `format_exc_info` — трейсбеки исключений → поле `exception`.

Рендерер выбирается по `LOG_FORMAT`:
- `json` → `structlog.processors.JSONRenderer()` (боевой вариант, для Loki);
- `console` → `structlog.dev.ConsoleRenderer()` (человекочитаемый вывод).

Порог логирования — `INFO` (`make_filtering_bound_logger(logging.INFO)`).

### 1.3 Sink'и (куда пишутся логи)

| Режим | Куда | Назначение |
|---|---|---|
| `APP_ENV=prod` | только `stdout` | контейнерный рантайм, stdout собирает Docker/Loki |
| `APP_ENV=dev` | `stdout` + дублирование в файл `logs/app.log` | отладка без контейнера |

`_FileLogger` создаёт каталог при необходимости, пишет строки в UTF-8, дописывает (append). В prod файл не используется — только для локальной разработки.

### 1.4 Маскирование ПДн и секретов (LOG-02)

**Статические списки полей** (регистронезависимо, рекурсивно по вложенным dict/list):

- `PII_FIELDS` (allowlist): `fio`, `full_name`, `passport`, `passport_serial`, `passport_number`, `account`, `account_number`, `inn`, `ogrnip`, `kpp`, `phone`, `email`, `birth_date`, `snils`.
- `SECRET_FIELDS` (denylist): `password`, `secret`, `token`, `api_key`, `dsn`, `authorization`.

Значение заменяется на `"***"`, **ключ поля сохраняется** (не drop — поле видно в логе, значение скрыто).

**Regex-fallback** — ПДн в свободном тексте (event-строка и строковые значения полей). Порядок паттернов от длинных к коротким, чтобы 20-значный счёт не съедался 10-значным ИНН:

| Паттерн | Что ловит |
|---|---|
| `\b\d{16,20}\b` | счета/карты (16–20 цифр) |
| `\b\d{4}\s?\d{6}\b` | серия/номер паспорта (4+6 цифр) |
| `\b\d{3}-\d{3}-\d{3}\s\d{2}\b` | СНИЛС (3-3-3 2) |
| телефон `+7`/`8` с разделителями | российский телефон |
| `\b(?:10|12 цифр)\b` | ИНН (10 или 12 цифр) |

**Служебные ключи** (`request_id`, `level`, `timestamp`, `event`, `logger`, `filename`, `lineno`, `exc_info`) не маскируются — их значения (UUID, ISO-дата, структура) не должны ломаться regex-ом.

**Важно про `event`:** ключ `event` по имени не маскируется, но его **значение** сканируется regex-паттернами — ПДн в свободном тексте (например, в сообщениях об ошибках) всё равно попадёт под маскирование.

### 1.5 Request-id трассировка (LOG-01/03)

`RequestIdMiddleware` — pure-ASGI middleware, живёт в `src/app/core/middleware/request_id.py`, подключается в `main.py` через `app.add_middleware(...)`. На каждый запрос:

1. `clear_contextvars()` — сброс контекста между запросами.
2. `_extract_request_id(scope)` — берёт заголовок `X-Request-ID` клиента (обрезанный до 128 символов) или генерирует `uuid4().hex`.
3. `bind_contextvars(request_id=...)` — `request_id` попадает в **каждое** лог-событие запроса.
4. В HTTP-ответ добавляется заголовок `x-request-id` — клиент может сослаться на него при обращении в поддержку.
5. После ответа логируется событие `http_request` с `method`, `path`, `status`, `duration_ms` (по `time.monotonic()`).

Связка: **запрос → лог → ответ** с одним идентификатором. Один `request_id` связывает все события, порождённые обработкой запроса, включая события из use-cases и audit-модуля.

### 1.6 Что логируется по умолчанию (покрытие — капитальное)

**Правило:** каждое действие в приложении должно порождать **три события**: вход в метод (info), ключевая точка внутри (info/debug), выход из метода (info или error). Это даёт полную трассировку запроса от входа в router до ответа клиенту.

#### 1.6.1 Уровень router'а (FastAPI endpoints)

Каждый endpoint обязан логировать:

| Событие | Уровень | Поля | Когда |
|---|---|---|---|
| `router_request_start` | info | `method`, `path`, `request_id` | в начале обработки запроса |
| `router_request_end` | info | `method`, `path`, `status`, `duration_ms`, `request_id` | после успешного ответа |
| `router_request_error` | error | `method`, `path`, `status`, `duration_ms`, `request_id`, `error_code` | при Err → HTTPException |

Где логировать: в `router.py` каждого модуля, до вызова use_case и после. Пример:

```python
@router.post("/api/v1/kyc/submit")
async def submit_kyc(request: Request, dto: KycSubmitDTO):
    log = structlog.get_logger()
    log.info("router_request_start", method="POST", path="/api/v1/kyc/submit")
    result = await public_api.submit_kyc(dto)
    if result.is_err():
        log.error("router_request_error", method="POST", path="/api/v1/kyc/submit",
                  status=400, error_code=result.error.code)
        raise _map_kyc_error(result.error)
    log.info("router_request_end", method="POST", path="/api/v1/kyc/submit", status=200)
    return result.value
```

#### 1.6.2 Уровень use_case'а

Каждый use_case обязан логировать:

| Событие | Уровень | Поля | Когда |
|---|---|---|---|
| `use_case_start` | info | `use_case` (имя класса), `request_id`, ключевые поля DTO (без ПДн) | в начале `execute()` |
| `use_case_step` | debug/info | `use_case`, `step` (описание шага), `request_id` | на каждом существенном шаге (вызов репозитория, проверка прав, публикация события) |
| `use_case_end` | info | `use_case`, `request_id`, `result` (успех/ошибка) | в конце `execute()` |
| `use_case_error` | error | `use_case`, `request_id`, `error_code`, `error_message` | при возврате Err |

Где логировать: внутри `execute()` каждого use_case. Пример:

```python
class SubmitKycUseCase:
    async def execute(self, dto: KycSubmitDTO) -> Result[KycSubmitResult, DomainError]:
        log = structlog.get_logger()
        log.info("use_case_start", use_case="SubmitKycUseCase", client_id=dto.client_id)

        # Шаг 1: проверка прав
        log.debug("use_case_step", use_case="SubmitKycUseCase", step="check_authority")
        # ... проверка прав ...

        # Шаг 2: сохранение в БД
        log.debug("use_case_step", use_case="SubmitKycUseCase", step="save_to_db")
        # ... сохранение ...

        # Шаг 3: публикация события
        log.debug("use_case_step", use_case="SubmitKycUseCase", step="publish_event")
        # ... публикация ...

        log.info("use_case_end", use_case="SubmitKycUseCase", result="success")
        return Ok(KycSubmitResult(...))
```

#### 1.6.3 Уровень repository'а

Repository — тонкий слой, но каждый запрос к БД должен быть виден:

| Событие | Уровень | Поля | Когда |
|---|---|---|---|
| `repo_query` | debug | `repository`, `operation` (select/insert/update/delete), `table`, `request_id` | перед выполнением запроса |
| `repo_query_error` | error | `repository`, `operation`, `table`, `request_id`, `error` | при ошибке БД |

Где логировать: в методах `repository.py` каждого модуля. Пример:

```python
class KycRepository:
    async def save(self, kyc: Kyc) -> None:
        log = structlog.get_logger()
        log.debug("repo_query", repository="KycRepository", operation="insert", table="kyc_documents")
        # ... sqlalchemy insert ...
```

**Примечание:** repository не знает про `request_id` — его нужно пробрасывать через контекст (через `uow` или через параметр метода). Логировать можно через общий `logger` с `bind_contextvars(request_id=...)` в use_case.

#### 1.6.4 Уровень public_api / event_handlers

| Событие | Уровень | Поля | Когда |
|---|---|---|---|
| `public_api_call` | debug | `public_api` (имя протокола), `method`, `request_id` | при вызове метода из другого модуля |
| `event_handler_start` | info | `event` (имя события), `request_id` | при получении события |
| `event_handler_end` | info | `event`, `request_id` | после успешной обработки события |
| `event_handler_error` | error | `event`, `request_id`, `error` | при ошибке обработки события |

#### 1.6.5 Что уже есть (автоматически)

- `RequestIdMiddleware` логирует `http_request` для каждого запроса (method, path, status, duration_ms) — это покрывает слой router'а на уровне ASGI.
- `unhandled_exception` — непредвиденные ошибки (500), с трейсбеком.

#### 1.6.6 Итого: минимальный набор событий для полного запроса

Для одного запроса `POST /api/v1/kyc/submit` должно быть минимум:

1. `http_request` (автоматически, из middleware) — вход/выход на уровне ASGI.
2. `router_request_start` — вход в router.
3. `use_case_start` — вход в use_case.
4. `use_case_step` × N — шаги внутри use_case (проверка прав, сохранение, публикация события).
5. `repo_query` × N — запросы к БД.
6. `use_case_end` — выход из use_case.
7. `router_request_end` — выход из router.

Если запрос завершился ошибкой — вместо `router_request_end` / `use_case_end` логируется `router_request_error` / `use_case_error` / `repo_query_error`.

**Правило для кода:** если в use_case есть хотя бы один `return Err(...)` — рядом обязательно должен быть `log.error("use_case_error", ...)`. Если в router есть `raise _map_*_error(...)` — рядом обязательно `log.error("router_request_error", ...)`.

### 1.7 Аудит (AGENTS.md §12)

Критичные операции (подпись, смена статуса KYC, платёжка) порождают события, которые слушает `audit/`-модуль; `audit_logs` — append-only таблица. **Это отдельный контур от логов**: аудиторские записи живут в БД, логи — только для эксплуатации и расследований. Аудит не заменяет логи и наоборот.

---

## 2. Формат лога: обязательные поля

Формат — один JSON-объект на строку (prod, `LOG_FORMAT=json`). Это контракт между приложением и Loki: **поля раздела 2.2 обязательны в каждом событии**, без них событие считается дефектом (не пройдёт ревью).

### 2.1 Базовый формат (текущий)

Что сейчас реально отдаёт `JSONRenderer` после цепочки processors:

```json
{
  "request_id": "a1b2c3d4e5f6...",
  "level": "info",
  "timestamp": "2026-12-15T10:30:00.123456Z",
  "event": "http_request",
  "method": "POST",
  "path": "/api/v1/kyc/submit",
  "status": 200,
  "duration_ms": 42.17
}
```

| Поле | Источник | Статус |
|---|---|---|
| `timestamp` | `TimeStamper(fmt="iso", utc=True)` | ✅ есть |
| `level` | `add_log_level` | ✅ есть |
| `event` | имя события (первый аргумент логгера) | ✅ есть |
| `request_id` | `RequestIdMiddleware` через contextvars | ✅ есть |
| `service` | — | ❌ нет — добавить |
| `env` | — | ❌ нет — добавить |
| `user_id` | — | ❌ нет — добавить в авторизованной зоне |

### 2.2 Обязательные поля каждого события

**Каждое** лог-событие в prod обязано содержать эти поля:

| Поле | Тип | Обязательность | Источник | Назначение |
|---|---|---|---|---|
| `timestamp` | string, ISO 8601, UTC | всегда | `TimeStamper` | Время события; Loki сортирует по нему |
| `level` | string (`debug`/`info`/`warning`/`error`) | всегда | `add_log_level` | Фильтрация, алерты по `error` |
| `event` | string, snake_case | всегда | аргумент логгера | Имя события (`router_request_start`, `use_case_step`, ...) — стабильный справочник, см. 1.6 |
| `service` | string | всегда | процессор в `configure_logging()` | Имя сервиса — `ex-service`. Метка потока Loki, обязательна для мульти-сервисной выборки |
| `env` | string (`dev`/`prod`) | всегда | процессор в `configure_logging()` | Окружение. Метка потока Loki |
| `request_id` | string (32 hex) | всегда, кроме фоновых задач и lifespan-событий | `RequestIdMiddleware` | Трассировка запроса; correlation с клиентом (заголовок `x-request-id`) |
| `user_id` | string (UUID) | **в авторизованной зоне** (см. 2.3) | auth middleware | Кто сделал действие; для ИБ-расследований |

Правила именования:
- `event` — snake_case, глагольная форма, из справочника (1.6); новые имена событий добавляются в этот документ.
- Имена полей — snake_case, английские (`duration_ms`, не `длительность`).
- Никаких значений полей, содержащих ПДн/секреты (см. 2.5).

### 2.3 Поля авторизованной зоны (user_id) — РЕАЛИЗОВАНО

В авторизованных эндпоинтах (после JWT-проверки `core/security.py`) каждое событие запроса обязано содержать `user_id`:

**Статус:** реализовано в change `add-core-security` (2026-12-15) — `src/app/core/security.py`, `get_current_user`.

| Поле | Источник | Назначение |
|---|---|---|
| `user_id` | claim `sub` из JWT Keycloak | Кто авторизован; ключевой 필д для ИБ-расследований («кто делал») |
| `session_id` | claim `sid` из JWT (или `auth_sessions.id`) | Связь события с сессией — склейка с `auth_sessions` и Keycloak UserSession |

**Механизм:** после успешной валидации JWT middleware/dependency делает `structlog.contextvars.bind_contextvars(user_id=..., session_id=...)` — и все последующие события запроса (router, use_case, repository, audit) автоматически несут `user_id`. `clear_contextvars()` в `RequestIdMiddleware` гарантирует, что в следующий запрос значения не протечут.

**Правило:** события в авторизованной зоне **без** `user_id` — дефект. Исключение: события до прохождения auth (например, `router_request_start` для публичной ручки) — там `user_id` отсутствует законно.

**Анонимная зона** (регистрация, вход): `user_id` отсутствует (пользователь ещё не идентифицирован); вместо него в событиях authz-модуля должен быть `login_hash` (HMAC логина, см. `docs/draft.md` §2.3) — чтобы можно было расследовать атаки на конкретную учётку, не раскрывая её.

### 2.4 Примеры готовых событий

**Неавторизованный запрос (вход):**

```json
{
  "timestamp": "2026-12-15T10:30:00.123456Z",
  "level": "info",
  "event": "router_request_end",
  "service": "ex-service",
  "env": "prod",
  "request_id": "a1b2c3d4e5f67890abcdef1234567890",
  "method": "POST",
  "path": "/api/v1/authz/login",
  "status": 200,
  "duration_ms": 187.4
}
```

**Авторизованный запрос (KYC):**

```json
{
  "timestamp": "2026-12-15T10:31:00.654321Z",
  "level": "info",
  "event": "use_case_start",
  "service": "ex-service",
  "env": "prod",
  "request_id": "b2c3d4e5f6a78901bcdef2345678901",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "session_id": "660e8400-e29b-41d4-a716-446655440001",
  "use_case": "SubmitKycUseCase",
  "step": "check_authority"
}
```

**Ошибка:**

```json
{
  "timestamp": "2026-12-15T10:32:00.111111Z",
  "level": "error",
  "event": "unhandled_exception",
  "service": "ex-service",
  "env": "prod",
  "request_id": "c3d4e5f6a7b89012cdef345678901234",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "path": "/api/v1/kyc/submit",
  "exception": "Traceback (most recent call last): ..."
}
```

**Фоновая задача (без запроса):** `request_id` отсутствует законно; обязательны `timestamp`, `level`, `event`, `service`, `env` + специфичные поля задачи (`task`, `attempt`).

### 2.5 Запрещено в логах

- Пароли, токены, ключи, DSN — никогда, ни в каком виде (поле под `SECRET_FIELDS` маскируется, но полагаться только на маскирование нельзя — поля не должно быть в вызове логгера).
- ПДн в открытом виде: ФИО, паспорт, СНИЛС, ИНН, счета, телефон, email — ни как поле, ни в свободном тексте. Маскирование — страховка, а не разрешение.
- OTP-коды (ни хеши, ни сами коды).
- Полный JWT (достаточно `user_id`/`sid`).
- Тела запросов/ответов целиком — только ключевые поля DTO без ПДн.

---

## 3. Что уже хорошо (не ломать)

1. **Маскирование в процессе приложения, до рендеринга.** Единственная точка контроля: ошибка в конфиге Loki/Docker не приведёт к утечке ПДн в хранилище логов.
2. **JSON в stdout в prod.** Канонический формат для Loki/Grafana: парсится на стороне сборщика, поля (`level`, `request_id`, `timestamp`) доступны для запросов и алертов.
3. **`request_id` в каждом событии.** Полная трассировка запроса; correlation через границу сервиса (заголовок возвращается клиенту).
4. **`clear_contextvars()` на каждый запрос.** Нет протечки контекста между запросами — и заодно гарантия, что `user_id` не протечёт в следующий запрос.
5. **Порог INFO.** Не тонет в debug-шуме; `console`-формат остаётся для разработки.
6. **Явный список processors в одном месте.** Легко ревьюить и тестировать.

---

## 4. Пробелы и риски (для ИБ)

| # | Риск | Текущее состояние | Severity |
|---|---|---|---|
| 1 | **Логи не собираются централизованно.** В `docker-compose.yml` нет Loki/сборщика. При падении контейнера логи уходят вместе с ним. | только stdout (и `logs/app.log` в dev) | Высокая |
| 2 | **Нет меток `service`/`env` в JSON.** Loki не может фильтровать по сервису/окружению без парсинга всего потока. | поля отсутствуют | Высокая |
| 3 | **Нет `user_id` в событиях авторизованной зоны.** Невозможно ответить на вопрос ИБ «кто совершил действие» по логам. | отсутствует | Высокая |
| 4 | **Нет retention-политики.** Логи не удаляются/не архивируются по расписанию. | отсутствует | Средняя |
| 5 | **Нет алертов.** Ошибка 500, всплеск ошибок, деградация — никто не узнает. | отсутствует | Средняя |
| 6 | **Секреты в env видны в `docker inspect` / compose.** `EX_DB_URL`, `VALKEY_URL`, `KC_CLIENT_SECRET` хранятся в `.env` открытым текстом. | `.env` + compose env | Средняя (для dev — приемлемо) |
| 7 | **Regex-fallback не покрывает все форматы.** Счета 13–15 цифр (не 16–20), паспорт без пробела (`1234567890`), почта в свободном тексте — не маскируются. | статические списки + regex | Средняя |
| 8 | **Нет rate-limit на логирование.** Спам запросов = спам логов = раздувание хранилища. | отсутствует | Низкая |
| 9 | **`logs/app.log` в dev не ротируется.** Файл растёт бесконечно. | `_FileLogger` append-only | Низкая (только dev) |

---

## 5. Целевая схема: Loki + Grafana

### 5.1 Поток данных

```
ex-service (stdout, JSON)
        │
        ▼
Docker logging driver (json-file / syslog)
        │
        ▼
Loki (приём, парсинг, индексация по меткам)
        │
        ▼
Grafana (запросы LogQL, дашборды)
        │
        ▼
Alertmanager (алерты по ошибкам/аномалиям)
```

### 5.2 Компоненты

| Компонент | Роль | Почему |
|---|---|---|
| **Loki** | Хранилище логов. Парсит JSON-поток, индексирует по меткам (уровень, сервис, request_id). | Дешевле Elasticsearch: нет полного текста, только метки + LogQL. Нативно интегрируется с Grafana. |
| **Grafana** | Визуализация и запросы. Дашборды: ошибки, latency, всплески по endpoint'ам. | Стандарт де-факто; Loki — его источник логов из коробки. |
| **Promtail / Docker driver** | Сборщик логов с контейнеров. | Для Docker Compose достаточно **logging driver** (`json-file` или `syslog`) + Loki в режиме приёмщика; отдельный Promtail не обязателен. |
| **Alertmanager** | Алерты: `status>=500`, всплеск `duration_ms`, отсутствие событий `app_startup`. | Loki Alerting rules → Alertmanager → канал (Telegram/email). |

### 5.3 Метки (labels) в Loki

Из каждого JSON-события в Loki должны попадать (через structured metadata или derived labels):

- `level` — `info` / `warning` / `error`;
- `service` — `ex-service`;
- `env` — `dev` / `prod`;
- `request_id` — **derived label** (из поля JSON, не дёргает Loki-индекс, но доступен в запросах);
- `method`, `path` — для запросов к API (из события `http_request`).

**Правило низких кардинальностей:** в метки потока Loki идут только `service`, `env`, `level` (мало комбинаций). `request_id`, `user_id`, `path` — **не метки потока**, а поля JSON, к которым Loki обращается через `| json`. Иначе индекс Loki раздувается на каждый запрос.

### 5.4 Примеры LogQL-запросов

```logql
# Все ошибки за последний час
{service="ex-service", level="error"}

# Запросы по конкретному endpoint'у с ошибкой 500
{service="ex-service"} | json | path="/api/v1/kyc/submit" | status="500"

# Трассировка по request_id (через Grafana Explore)
{service="ex-service"} | json | request_id="a1b2c3d4e5f6"

# Все действия конкретного пользователя (авторизованная зона)
{service="ex-service"} | json | user_id="550e8400-e29b-41d4-a716-446655440000"

# Суммарная длительность запросов по endpoint'ам (для latency-дашборда)
sum by (path) (avg_over_time({service="ex-service"} | json | unwrap duration_ms [5m]))
```

### 5.5 Алерты (минимальный набор)

| Алерт | Условие | Канал |
|---|---|---|
| Ошибка 500 | `count_over_time({level="error"}[5m]) > 10` | Telegram/email |
| Деградация latency | `avg(duration_ms) > 1000` в течение 5 минут | Telegram/email |
| Нет событий старта | отсутствие `app_startup` за 10 минут | Telegram/email |

### 5.6 Retention

- Loki: retention 30 дней (настраивается в `loki.schema_config`), сжатие — `gzip`/`snappy`.
- Alertmanager-история: 7 дней.
- Для ИБ: логи должны быть доступны для расследования минимум 30 дней; при инциденте — заморозить retention для затронутого периода.
- Cross-ref: `docs/draft.md` Q6 фиксирует retention логов на уровне проекта — согласовать с этим разделом при финализации.

### 5.7 Доступ (для ИБ)

- Grafana — только по VPN/SSO (не выставлять в интернет).
- Loki API — только внутри сети docker-compose (порт 3100 не публиковать наружу).
- Ревизия доступов: раз в квартал.

---

## 6. Что нужно сделать в коде

1. **Добавить обязательные поля `service`/`env` в каждое событие** (пробел #2, раздел 2.2):
   - в `configure_logging()` добавить processor, который подмешивает `service="ex-service"` и `env=settings.app_env` в event_dict.
2. **Привязать `user_id`/`session_id` в авторизованной зоне** (пробел #3, раздел 2.3):
   - в `core/security.py` (`get_current_user`) после валидации JWT делать `bind_contextvars(user_id=sub, session_id=sid)`.
3. **Закрыть пробел regex-fallback** (пробел #7):
   - добавить паттерн для 13–15-значных чисел (счета);
   - добавить паттерн для паспорта без пробела (`\b\d{10}\b` с проверкой контекста, чтобы не ложносрабатывать на ИНН);
   - рассмотреть masking email в свободном тексте (`[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}`).
4. **Внедрить капитальное покрытие событиями из 1.6** (`router_request_*`, `use_case_*`, `repo_query*`, `event_handler_*`) — по мере реализации модулей; правила ревью: каждый use_case и router обязан логировать вход/выход.
5. **Ротация `logs/app.log`** в dev (пробел #9): добавить `logging.handlers.RotatingFileHandler` или ограничить размер в `_FileLogger`.
6. **Rate-limit** на логирование (пробел #8) — опционально, через middleware-счётчик или Loki side.

---

## 7. docker-compose: как должно быть (НЕ менять сейчас)

> Раздел — описание целевого состояния. `docker-compose.yml` пока не трогаем.

### 7.1 Сервисы, которые должны появиться

```yaml
  loki:
    image: grafana/loki:3.x
    ports:
      - "127.0.0.1:3100:3100"   # только localhost, не наружу
    volumes:
      - loki-data:/loki
    command: -config.file=/etc/loki/local-config.yaml

  grafana:
    image: grafana/grafana:11.x
    ports:
      - "${GRAFANA_PORT:-3000}:3000"
    environment:
      GF_SECURITY_ADMIN_PASSWORD__FILE: /run/secrets/grafana_admin_password
    depends_on:
      - loki
```

### 7.2 Logging driver для ex-service

```yaml
  ex-service:
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
```

### 7.3 Secrets

Пароль Grafana — через Docker secrets или `env_file` с `chmod 600`, не в открытом виде в compose.

---

## 8. План работ

| # | Задача | Раздел | Приоритет | Оценка |
|---|---|---|---|---|
| 1 | Поля `service`/`env` в JSON-событиях | 2.2, 6.1 | Высокий | 1–2 ч |
| 2 | `user_id`/`session_id` через bind_contextvars в auth | 2.3, 6.2 | Высокий | 1–2 ч |
| 3 | Закрыть пробелы regex-fallback (13–15 цифр, паспорт без пробела, email) | 4 #7, 6.3 | Высокий | 2–3 ч |
| 4 | Капитальное покрытие: события router/use_case/repo/event_handler | 1.6, 6.4 | Высокий | по модулям |
| 5 | Ротация `logs/app.log` в dev | 6.5 | Низкий | 1 ч |
| 6 | Добавить Loki + Grafana в docker-compose (когда разрешат) | 7 | Высокий | 2–3 ч |
| 7 | Настроить retention + алерты в Loki/Grafana | 5.5, 5.6 | Средний | 2 ч |
| 8 | Ревизия доступов Grafana/Loki (SSO/VPN) | 5.7 | Средний | 1 ч |

---

## 9. Ссылки

- Код: `src/app/core/logger.py`, `src/app/core/middleware/request_id.py`, `src/app/main.py` (lifespan), `src/app/core/config.py`.
- Регламент: `instructions/architecture.md` §12 (безопасность и аудит).
- Черновик проекта: `docs/draft.md` (стек: Loki/Grafana; authz-события и retention — Q6).