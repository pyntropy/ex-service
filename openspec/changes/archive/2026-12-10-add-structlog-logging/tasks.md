# Tasks

## 1. Логгер: configure_logging + RequestIdMiddleware

- [x] 1.1 Создать `src/app/core/logger.py`: `configure_logging(settings: Settings) -> None` — structlog.configure с processors `[merge_contextvars, add_log_level, TimeStamper(fmt="iso", utc=True), mask_sensitive, format_exc_info, JSONRenderer()]`, wrapper_class filtering_bound_logger(INFO), PrintLoggerFactory(file=sys.stdout), cache_logger_on_first_use=True. Проверка: `python -m py_compile src/app/core/logger.py`; `grep -c 'structlog.configure' src/app/core/logger.py` = 1.
- [x] 1.2 Реализовать `RequestIdMiddleware` (pure-ASGI) в `src/app/core/logger.py`: на каждый запрос `clear_contextvars()`; заголовок `X-Request-ID` из scope headers (обрезка до 128 символов) или `uuid.uuid4().hex`; `bind_contextvars(request_id=...)`; перехват `http.response.start` → добавить заголовок `x-request-id` в ответ; после ответа `logger.info("http_request", method=..., path=..., status=...)`. Проверка: `grep -c 'x-request-id' src/app/core/logger.py` >= 1.
- [x] 1.3 Интегрировать в `src/app/main.py`: lifespan (`settings = get_settings()`, `configure_logging(settings)`), `app.add_middleware(RequestIdMiddleware)`. Проверка: `grep -c 'RequestIdMiddleware' src/app/main.py` >= 1; `grep -c 'configure_logging' src/app/main.py` >= 1.

## 2. Маскирование: allowlist/denylist + regex-fallback

- [x] 2.1 Добавить в `src/app/core/logger.py` константы `PII_FIELDS: frozenset[str]` (14 имён: fio, full_name, passport, passport_serial, passport_number, account, account_number, inn, ogrnip, kpp, phone, email, birth_date, snils) и `SECRET_FIELDS: frozenset[str]` (6 имён: password, secret, token, api_key, dsn, authorization). Проверка: множества в файле; `grep -c 'PII_FIELDS' src/app/core/logger.py` >= 1.
- [x] 2.2 Реализовать `mask_sensitive(logger, method_name, event_dict) -> MutableMapping[str, Any]`: ключи, чей `key.lower()` в объединении PII_FIELDS/SECRET_FIELDS → `***` (маскирование, не drop); рекурсивный обход вложенных dict/list; служебные ключи (request_id, level, timestamp, event, logger, filename, lineno, exc_info) исключены по имени; regex-fallback `PII_PATTERNS` к строковым значениям (порядок: счета/карты 16–20 → паспорт → СНИЛС → телефон → ИНН 10/12) с `\b`-границами. Проверка: `grep -c 'mask_sensitive' src/app/core/logger.py` >= 2 (определение + место в цепочке).
- [x] 2.3 Создать `src/tests/unit/test_masking.py`: тесты на каждый из 14 allowlist + 6 denylist ключей (parametrize), регистронезависимость, вложенность dict/list, служебные ключи не трогаются; regex-кейсы: телефон +7…, паспорт, СНИЛС, ИНН 10/12, счёт/карта; негативные: UUID request_id, ISO timestamp, чистый текст. Проверка: `cd src && uv run pytest tests/unit/test_masking.py -q` — все passed (>= 24 кейсов полей + regex + негативные).

## 3. Dev-файл логов

- [x] 3.1 Расширить `configure_logging` dev-дублированием: при `settings.app_env == "dev"` — второй sink в файл (`logs/app.log`, создаётся при первом событии); prod — только stdout. Добавить `logs/` в `.gitignore`. Проверка: `grep -c 'logs/' .gitignore` >= 1; тест в `tests/unit/test_logger.py`: dev → файл создаётся и содержит событие; prod → файл не создаётся.

## 4. Интеграционный тест request-id

- [x] 4.1 Создать `src/tests/integration/test_request_id.py`: TestClient(app) — запрос с `X-Request-ID: test-rid-123` → ответ содержит этот заголовок; запрос без заголовка → непустой UUID; два запроса → разные request_id; JSON-лог (capsys) содержит request_id, равный заголовку ответа. Проверка: `cd src && uv run pytest tests/integration/test_request_id.py -q` — все passed (>= 4 теста).

## 5. Проверка качества

- [x] 5.1 `cd src && uv run ruff check app tests && uv run ruff format --check app tests` — чисто. `cd src && uv run pytest -q` — весь набор passed (регрессии health/config/migrations нет). Проверка: exit 0, нет "failed"/"error".

## Workflow follow-up

- После архивации: `openspec archive add-structlog-logging` обновит `openspec/specs/observability/logging/spec.md`.
- Отложенные GSD-планы (01-04 Task 2 .env-активация, документирование команды миграций в AGENTS.md) — не в scope; можно отдельным change.