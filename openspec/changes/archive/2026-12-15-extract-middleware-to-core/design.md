# Design

## Context

Мотив — в proposal.md. Текущее состояние: `RequestIdMiddleware` (pure-ASGI, `__init__(app)` +
`async __call__(scope, receive, send)`) объявлен в `src/app/core/logger.py` рядом с
`configure_logging`, маскированием и dev-логгерами; подключается в `src/app/main.py` через
`app.add_middleware(RequestIdMiddleware)`. Логгер использует `structlog.contextvars` —
middleware зависит от неё только на уровне API (clear/bind), не от internals.

Ограничения: код только в `src/app/`; `.planning/architecture.md` — источник правды по
структуре (правка регламента — отдельная задача); поведение приложения не меняется
(рефакторинг размещения, не поведения).

## Goals / Non-Goals

**Goals:**

- Каталог `src/app/core/middleware/` — дом всех middleware (сейчас один, в планах rate-limit/IP-блоки).
- `RequestIdMiddleware` переносится без изменения поведения: те же тесты проходят.
- `logger.py` остаётся только про логирование.

**Non-Goals:**

- Rate-limit / IP-блоки middleware (отдельная задача).
- Формат request-id `req_` (открытый вопрос `docs/middleware/request-id.md` §8).
- Правка `.planning/architecture.md` и docker-compose.

## Decisions

### D1: Каталог `core/middleware/`, а не `core/` файлами

Один класс — один файл: `core/middleware/request_id.py` + `__init__.py` с экспортом
`RequestIdMiddleware` (удобный публичный API пакета). Альтернатива — файл
`core/request_id.py` рядом с `logger.py`: отвергнута, потому что в планах 2–3 middleware,
и каталог даёт им общий дом и единый публичный контракт (`from app.core.middleware import ...`).

### D2: `__init__.py` экспортирует классы

`core/middleware/__init__.py` реэкспортирует `RequestIdMiddleware`. Точка импорта для
`main.py` — `from app.core.middleware import RequestIdMiddleware`. Альтернатива — импорт
из конкретного модуля: оставлен как внутренний вариант, но публичный путь — пакет.

### D3: Зависимость от structlog.contextvars сохраняется

Middleware остаётся связанным с логгером семантически (request_id — поле каждого лога),
но файловая связь разрывается: `logger.py` больше не содержит ASGI-кода, middleware
импортирует `structlog` напрямую. Обратная зависимость (`logger.py` → middleware) не нужна.
Альтернатива — оставить re-export в `logger.py` (`from ... import RequestIdMiddleware`):
отвергнута — не чистит `logger.py`.

### D4: Тесты не переписываются, кроме импортов

`src/tests/integration/test_request_id.py` тестирует через `app.main` — импорт не затрагивает.
`src/tests/unit/test_logger.py` использует только `configure_logging` — не затрагивает.
Юнит-тестов на middleware отдельно нет (проверка — интеграционными); новые тесты не добавляем
(поведение не меняется).

## Risks / Trade-offs

- [Слом старых импортов] → grep по репозиторию перед удалением; единственный внешний
  импорт — `main.py`. Проверка: `openspec validate` + `uv run pytest` + `uv run ruff check`.
- [Расхождение с документацией] → обновить ссылки в `docs/middleware/request-id.md` и
  `docs/infrastructure/logging.md` в той же задаче.
- [Регламентarchitecture.md отстал] → принято: правка структуры — отдельная задача
  (out of scope), в proposal зафиксировано.