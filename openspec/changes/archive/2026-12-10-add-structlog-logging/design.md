# Design

## Context

См. proposal.md — Why. Текущее состояние: `src/app/core/config.py` есть (`Settings` с полями `app_env`, `log_format`, обязательные `ex_db_url`/`valkey_url`); `src/app/main.py` — каркас FastAPI с health-эндпоинтом (БД не проверяет); `src/app/core/logger.py` отсутствует; structlog в зависимостях. Источник решений — GSD-фаза 1 (`.planning/phases/01-.../01-CONTEXT.md`), залоченные решения:

- **D-01:** JSON в stdout + дубль в файл в dev; prod — только stdout; `LOG_FORMAT` переключает формат.
- **D-02:** request-id через middleware: `X-Request-ID` клиента или UUID; contextvar + structlog processor.
- **D-03:** allowlist ПДн (14 полей) → `***`.
- **D-04:** denylist секретов (6 полей) → `***` (маскирование, не drop).
- **D-05:** regex-fallback по значениям (телефон, паспорт, СНИЛС, ИНН, счета/карты).

## Goals / Non-Goals

**Goals:**
- `configure_logging(settings)` — structlog-цепочка: merge_contextvars → add_log_level → TimeStamper → **mask_sensitive** → format_exc_info → JSONRenderer; PrintLoggerFactory в stdout.
- `RequestIdMiddleware` (pure-ASGI): clear_contextvars → заголовок/UUID → bind_contextvars; заголовок ответа `X-Request-ID`; событие `http_request`.
- `mask_sensitive` — процессор: PII_FIELDS/SECRET_FIELDS по имени + regex-fallback по строкам, рекурсивно.
- Dev-файл логов (APP_ENV=dev), prod — stdout only.
- Unit + integration тесты; ruff чисто; регрессии нет.

**Non-Goals:**
- Loki/Alloy/Prometheus/Grafana (фаза 2).
- Health с проверкой БД (DB-01), UoW/event_bus, модули.
- Маскирование в HTTP-ответах API (RFC 7807 — отдельный контур).

## Decisions

### 1. Процессор маскирования встраивается в configure_logging, а не отдельным слоем

Один явный список processors в `configure_logging` (AGENTS.md: «цепочка должна быть явным списком в одном месте»). `mask_sensitive` стоит после `TimeStamper` и до `format_exc_info`/рендерера: request_id уже в dict, рендер видит только маскированные значения.

**Альтернатива:** отдельный wrapper-рендерер — отклонено, ломает «явный список» и тестируемость процессора напрямую.

### 2. Pure-ASGI middleware, а не BaseHTTPMiddleware

`RequestIdMiddleware` — pure-ASGI класс (`__call__(scope, receive, send)`): минимальные накладные расходы, перехват `http.response.start` для заголовка ответа. Это же решение было в GSD-плане 01-01.

### 3. Порядок regex-паттернов: от длинных к коротким

PII_PATTERNS: (1) счета/карты `\b\d{16,20}\b`, (2) паспорт `\b\d{4}\s?\d{6}\b`, (3) СНИЛС `\b\d{3}-\d{3}-\d{3}\s\d{2}\b`, (4) телефон `(?:\+7|8)[\s(-]*\d{3}...`, (5) ИНН `\b(?:\d{10}|\d{12})\b`. Иначе 20-значный счёт частично съедался бы 10-значным ИНН-паттерном. Границы `\b` не дают matchить цифры внутри длинного hex (UUID request_id) и ISO timestamp.

### 4. Dev-файл через второй sink, не через FileHandler std logging

structlog PrintLoggerFactory пишет в stdout; для dev-дубля добавляется второй factory, пишущий в файл (`logs/app.log`, каталог в .gitignore). Prod (`APP_ENV=prod`) — только stdout. Переключение через `settings.app_env`.

**Альтернатива:** logging.FileHandler + std logging bridge — отклонено, смешивает два мира логирования; structlog-native подход чище.

### 5. Служебные ключи исключаются из маскирования по имени

`request_id`, `level`, `timestamp`, `event`, `logger`, `filename`, `lineno`, `exc_info` — не маскируются по имени (значения UUID/ISO не должны ломаться regex'ом). Это фиксирует prohibitions из GSD-плана 01-02: «Regex-fallback не должен ломать служебные поля».

## Risks / Trade-offs

- [Allowlist неполон для новых полей] → regex-fallback как второй рубеж; полнота allowlist считается достаточной для фазы 1 (flagged assumption из GSD 01-02); список расширяется локально (reversible).
- [Regex ломает служебные поля] → негативные тесты на UUID request_id и ISO timestamp; `\b`-границы.
- [Dev-файл раздувается] → каталог `logs/` в .gitignore; в prod файл не создаётся.
- [Интеграционный тест request-id требует TestClient] → БД не нужна (health не проверяет БД в этом change), тесты работают без compose.

## Migration Plan

1. Реализовать `src/app/core/logger.py` (configure_logging + RequestIdMiddleware + mask_sensitive + PII/SECRET constants + PII_PATTERNS).
2. Интегрировать в `main.py` (lifespan + middleware).
3. Dev-файл: `logs/` + .gitignore.
4. Тесты: unit (masking, logger) + integration (request_id).
5. Rollback: удалить logger.py и интеграции в main.py — изменения обратимы.

## Open Questions

Нет — все решения унаследованы от D-01..D-05 и GSD-планов 01-01/01-02/01-04.