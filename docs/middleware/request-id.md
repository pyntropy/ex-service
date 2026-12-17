# RequestIdMiddleware

**Файл:** `src/app/core/middleware/request_id.py`
**Дата:** 2026-12-15
**Статус:** текущее состояние (реализовано, GSD-план 01-01, D-02; вынесен из `core/logger.py` — openspec `extract-middleware-to-core`)

## Оглавление

- [0. TL;DR](#0-tldr)
- [1. Назначение](#1-назначение)
- [2. Реализация: pure-ASGI, а не BaseHTTPMiddleware](#2-реализация-pure-asgi-а-не-basehttpmiddleware)
- [3. Логика работы](#3-логика-работы)
  - [3.1 Извлечение request-id](#31-извлечение-request-id)
  - [3.2 Contextvar и трассировка](#32-contextvar-и-трассировка)
  - [3.3 Заголовок ответа](#33-заголовок-ответа)
  - [3.4 Событие http_request](#34-событие-http_request)
- [4. Подключение](#4-подключение)
- [5. Взаимодействие с логированием](#5-взаимодействие-с-логированием)
- [6. Формат и ограничения request-id](#6-формат-и-ограничения-request-id)
- [7. Тесты](#7-тесты)
- [8. Открытые вопросы / планы](#8-открытые-вопросы--планы)
- [9. Ссылки](#9-ссылки)

---

## 0. TL;DR

- Единственный middleware приложения: `RequestIdMiddleware` (pure-ASGI), подключён в `main.py` через `app.add_middleware(RequestIdMiddleware)`.
- На каждый запрос: генерирует/забирает `request_id`, кладёт его в contextvar (structlog) — все логи запроса автоматически содержат `request_id` — и возвращает `X-Request-ID` в заголовке ответа.
- After-response логирует событие `http_request` (method, path, status, duration_ms).
- Связан с `docs/infrastructure/logging.md` (раздел 1.5) и `docs/API/errors.md` (поле `error.request_id`).

---

## 1. Назначение

Request-id — сквозной трассировщик запроса: «запрос → логи → ответ → ошибки».
Нужен для:

- **ИБ-расследований:** по `request_id` из ответа/ошибки клиенту можно найти все серверные логи, связанные с конкретным запросом.
- **Корреляции** между сервисами/клиентом: клиент присылает свой `X-Request-ID` — он сохраняется вместо генерируемого.
- **Логирования времени обработки:** `duration_ms` в событии `http_request`.

Без middleware пришлось бы передавать request_id вручную через каждый слой; с contextvar + structlog-процессором `merge_contextvars` это происходит автоматически.

## 2. Реализация: pure-ASGI, а не BaseHTTPMiddleware

Класс `RequestIdMiddleware` реализован как ASGI-обёртка (`__init__(app)` + `async __call__(scope, receive, send)`), а не через `BaseHTTPMiddleware` из Starlette. Причины (см. `openspec/changes/archive/2026-12-10-add-structlog-logging/design.md`, раздел 2):

- `BaseHTTPMiddleware` создаёт лишние задачи и ломает поток streaming-ответов;
- чистый ASGI даёт полный контроль над `send` — можно перехватить `http.response.start` и добавить заголовок до отправки;
- меньше накладных расходов на каждый запрос.

Класс живёт в `src/app/core/middleware/request_id.py` — каталог `core/middleware/`
является домом всех middleware (правило: `docs/draft.md` §6.5, `instructions/architecture.md`).

## 3. Логика работы

Порядок действий на каждый запрос:

```
1. structlog.contextvars.clear_contextvars()        # сброс от предыдущего запроса
2. request_id = заголовок X-Request-ID клиента      # обрезка до 128 символов
   или uuid.uuid4().hex                              # если заголовка нет
3. structlog.contextvars.bind_contextvars(request_id=request_id)
4. await self.app(scope, receive, send_wrapper)     # send_wrapper перехватывает
   # http.response.start и добавляет x-request-id к ответу
5. duration_ms = round((monotonic() - start) * 1000, 2)
6. structlog.get_logger().info("http_request", method, path, status, duration_ms)
```

### 3.1 Извлечение request-id

`_extract_request_id(scope)`:

1. Ищет в ASGI-scope заголовок `x-request-id` (регистронезависимый поиск по байтам `b"x-request-id"`).
2. Если найден — декодирует utf-8 (`errors="replace"` — битые байты не роняют запрос) и **обрезает до `MAX_HEADER_LENGTH = 128` символов**: заголовок — недоверенный ввод клиента, в логах не должно быть мусора на мегабайты.
3. Если заголовка нет — `uuid.uuid4().hex` (32 hex-символа).

> Значение из заголовка клиента попадает в логи как есть (в пределах длины) — это осознанно: свой request_id клиент использует для своей корреляции.

### 3.2 Contextvar и трассировка

`bind_contextvars(request_id=...)` кладёт значение в contextvar structlog. Далее **любой лог в пределах запроса** (router, use_case, repository, exception handlers) автоматически содержит `request_id` — благодаря процессору `merge_contextvars` в цепочке `configure_logging`.

`clear_contextvars()` в начале запроса гарантирует, что значения не «протекут» между запросами (asyncio-задачи переиспользуются пулом).

### 3.3 Заголовок ответа

`send_wrapper` — обёртка над ASGI `send`. При сообщении `http.response.start`:

- сохраняет `status` для события `http_request` (дефолт — 500, если ответ так и не начат);
- добавляет к заголовкам ответа `x-request-id: <request_id>` — клиент видит идентификатор запроса и может использовать его в обращениях в поддержку/ИБ.

Заголовок добавляется **до** отправки, поэтому доступен и для success-ответов, и для ошибок.

### 3.4 Событие http_request

После завершения запроса (в любом случае — включая исключения, так как `send_wrapper` перехватывает начало ответа, а статус по умолчанию 500):

| Поле         | Тип      | Источник                          |
| ------------ | -------- | --------------------------------- |
| event        | string   | `http_request`                    |
| method       | string   | `scope["method"]`                 |
| path         | string   | `scope["path"]`                   |
| status       | int      | `http.response.start.status`      |
| duration_ms  | float    | время обработки, округл. до 0.01  |

Событие уходит в stdout с `request_id` (из contextvar) — по нему видно время обработки и статус каждого запроса.

## 4. Подключение

`src/app/main.py`:

```python
app.add_middleware(RequestIdMiddleware)
```

Порядок подключения — сразу после создания `app`, до регистрации роутеров и exception handlers (в `lifespan` инициализируется логирование — middleware работает только после старта приложения).

Позиция в стеке: middleware — внешний слой, обрамляет весь роутинг приложения. Если в проекте появятся другие middleware (rate-limit, CORS и т.п.), их место — рядом; порядок определяется через `app.add_middleware` (последний добавленный — самый внешний).

## 5. Взаимодействие с логированием

Middleware и `configure_logging` — две половины одной системы (см. `docs/infrastructure/logging.md`):

| Компонент              | Роль                                              |
| ---------------------- | ------------------------------------------------- |
| `RequestIdMiddleware`  | создаёт `request_id`, кладёт в contextvar          |
| `merge_contextvars`    | подмешивает contextvar в каждое событие structlog  |
| `mask_sensitive`       | маскирует ПДн/секреты в значениях (не в request_id) |

Служебные ключи (`request_id`, `level`, `timestamp`, …) не маскируются — их значения (UUID/ISO/структура) не должны ломаться regex-маскированием (`SERVICE_KEYS` в `logger.py`).

В авторизованной зоне (появится с модулем authz) к `request_id` добавится `user_id` — через `bind_contextvars(user_id=...)` после валидации JWT (logging.md, раздел 2.3).

## 6. Формат и ограничения request-id

- **Свой (сгенерированный):** `uuid.uuid4().hex` — 32 hex-символа, например `8f92k1a3...`.
- **Клиентский:** любой `X-Request-ID` до 128 символов (обрезка по `MAX_HEADER_LENGTH`).
- В `docs/API/errors.md` зафиксирован формат `req_<32 hex символов>` для ошибок — сейчас middleware отдаёт «голый» uuid4().hex. Приведение к `req_`-формату — открытый вопрос (см. раздел 8).

## 7. Тесты

Реализация и тесты — GSD-план `01-01` (фундамент). Проверка подключения: `grep -c 'RequestIdMiddleware' src/app/main.py >= 1`.

Юнит-тесты middleware (pure-ASGI класс тестируется без FastAPI): заголовок клиента сохраняется/обрезается, свой UUID генерируется, `clear_contextvars` не даёт протечек, заголовок ответа добавляется.

## 8. Открытые вопросы / планы

1. **Формат `req_`** — синхронизировать фактический формат с `docs/API/errors.md` (добавить префикс `req_` при генерации или переписать errors.md).
2. **Rate-limit middleware** — в `docs/draft.md` заложен middleware проверки IP-блоков и Valkey-счётчиков (не реализован).
3. **Порядок с будущими middleware** — зафиксировать порядок подключения при появлении CORS/rate-limit.

## 9. Ссылки

- [`docs/infrastructure/logging.md`](../infrastructure/logging.md) — логирование, раздел 1.5 (request-id трассировка).
- [`docs/API/errors.md`](../API/errors.md) — формат ошибок, поле `error.request_id`.
- `src/app/core/middleware/request_id.py` — реализация (`RequestIdMiddleware`).
- `src/app/core/logger.py` — логирование (`configure_logging`, маскирование).
- `src/app/main.py` — точка подключения (`app.add_middleware`, lifespan).
- `openspec/changes/archive/2026-12-10-add-structlog-logging/` — proposal/design/tasks по логированию.