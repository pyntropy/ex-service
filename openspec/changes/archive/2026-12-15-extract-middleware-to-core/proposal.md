# Proposal

## Why

`RequestIdMiddleware` (request-id трассировка запрос→лог→ответ, D-02) сейчас живёт внутри
`src/app/core/logger.py` — файл раздут до 380 строк и объединяет три разные ответственности:
конфигурацию structlog, маскирование ПДн и ASGI-middleware. Middleware — это не логирование,
а трассировка запросов; в целевой структуре `core/` (`.planning/architecture.md`) он не заявлен,
а в планах уже 2–3 новых middleware (rate-limit + IP-блоки, ТЗ `docs/draft.md` п. 5 / 10.1).
Разбрасывать их по `core/` — бардак. Решение зафиксировано в `docs/draft.md` §6.5:
каталог `src/app/core/middleware/`, pure-ASGI, по одному классу на файл.

## What Changes

- Новый пакет `src/app/core/middleware/` (`__init__.py` + `request_id.py`).
- Класс `RequestIdMiddleware` переносится из `core/logger.py` в `core/middleware/request_id.py`
  без изменения поведения (pure-ASGI, `clear_contextvars` → `bind_contextvars(request_id=...)`
  → заголовок `x-request-id` в ответ → событие `http_request`).
- `src/app/main.py` — импорт меняется на `app.core.middleware.request_id`.
- `src/app/core/logger.py` — остаётся только логирование (конфигурация, маскирование);
  `RequestIdMiddleware` из него удаляется, импорты `time`/`uuid`/ASGI-типов чистятся.
- Обновление импортов в тестах (если есть) и документации (`docs/middleware/request-id.md`,
  `docs/infrastructure/logging.md`).
- Правка `.planning/architecture.md`: добавить `core/middleware/` в целевую структуру
  и зафиксировать правило размещения middleware.
- **BREAKING**: нет — поведение приложения и публичный контракт не меняются.
- **Out of scope:** реализация rate-limit/IP-блоки middleware; формат request-id `req_`
  (открытый вопрос); любые изменения поведения логирования; docker-compose.

## Capabilities

### New Capabilities

- `observability/request-id`: request-id трассировка запросов (D-02) — генерация/принятие
  заголовка `X-Request-ID`, контекст structlog, заголовок ответа, событие `http_request`.
  Выделена как отдельная система-能力: сейчас поведение описано только в коде `logger.py`
  и документах, spec его не фиксирует.

### Modified Capabilities

- (нет — поведение логирования и request-id не меняется, только размещение кода)

## Impact

- Код: `src/app/core/logger.py` (−68 строк), `src/app/main.py` (импорт), новый
  `src/app/core/middleware/`.
- Тесты: `src/tests/integration/test_request_id.py` (через `app.main` — импорт не затрагивает),
  `src/tests/unit/test_logger.py` (только `configure_logging` — не затрагивает).
- Документация: `docs/middleware/request-id.md`, `docs/infrastructure/logging.md` (ссылки).
- Регламент: `.planning/architecture.md` — в этой же задаче добавить `core/middleware/`
  в целевую структуру и зафиксировать правило размещения middleware (задача 3.3).