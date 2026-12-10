# Proposal

## Why

Сервис сейчас не логирует ничего: `src/app/` содержит только `main.py` с health-эндпоинтом и `core/config.py`. Требование LOG-01/LOG-02/LOG-03 (REQUIREMENTS.md, фаза 1) и AGENTS.md §12 (маскирование ПДн) остаются незакрытыми. structlog уже в зависимостях (`src/pyproject.toml`), но не используется. Нужен сквозной контур логирования: структурированные JSON-логи, request-id трассировка, маскирование ПДн и секретов.

## What Changes

- **Логгер (LOG-01, LOG-03, D-01):** `src/app/core/logger.py` — `configure_logging(settings)`: structlog, JSON в stdout (для контейнерного рантайма и Loki), дублирование в файл в dev-режиме (`APP_ENV=dev`), переключение формата через `LOG_FORMAT` env.
- **Request-id (LOG-01, D-02):** `RequestIdMiddleware` (pure-ASGI): берёт заголовок `X-Request-ID` клиента (обрезка до 128 символов) или генерирует UUID; кладёт в contextvar → каждый лог содержит `request_id`; заголовок `X-Request-ID` возвращается в HTTP-ответ; событие `http_request` с method/path/status.
- **Маскирование ПДн/секретов (LOG-02, D-03/D-04/D-05):** процессор `mask_sensitive` в цепочке processors до рендерера: allowlist 14 полей ПДн (`fio`, `passport`, `account`, `inn`, …) → `***`; denylist 6 секретов (`password`, `secret`, `token`, `api_key`, `dsn`, `authorization`) → `***` (поле не удаляется); regex-fallback по строковым значениям (телефон +7…, паспорт, СНИЛС, ИНН 10/12 цифр, счета/карты 16–20 цифр); рекурсивный обход вложенных dict/list; служебные поля (`request_id`, `level`, `timestamp`, `event`) не маскируются.
- **Интеграция в приложение:** `main.py` — lifespan вызывает `configure_logging`, `app.add_middleware(RequestIdMiddleware)`; health-логирование.
- **Тесты:** unit-тесты маскирования (`tests/unit/test_masking.py`), интеграционный тест request-id (`tests/integration/test_request_id.py`), unit-тест логгера (`tests/unit/test_logger.py`).

## Capabilities

### New Capabilities

- `observability/logging`: структурированное логирование сервиса — JSON stdout, dev-файл, request-id трассировка (клиентский заголовок → ответ → логи), маскирование ПДн и секретов на уровне процессора.

### Modified Capabilities

Нет — существующие спеки (`database/migrations`) не меняются.

## Impact

- Новые файлы: `src/app/core/logger.py`, `src/tests/unit/test_masking.py`, `src/tests/unit/test_logger.py`, `src/tests/integration/test_request_id.py`.
- Модификации: `src/app/main.py` (lifespan + middleware), `.gitignore` (правило `logs/`).
- Зависимости: новых нет — `structlog>=26.1.0` уже в `src/pyproject.toml`/`uv.lock`.
- Конфиг: использует существующие поля `Settings` (`app_env`, `log_format`).
- БД: не затрагивается (логи не требуют БД; интеграционные тесты request-id работают через TestClient без живого postgres).

**Out of scope:** Loki/Alloy/Grafana (фаза 2 observability, OBS-01..04), Prometheus-метрики, health-эндпоинт с проверкой БД (DB-01), UoW/event_bus/модули, маскирование в ответах API (RFC 7807 — отдельный контур).