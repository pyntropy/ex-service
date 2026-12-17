# Spec: outbox-worker

## Purpose

Фоновая публикация доменных событий из таблицы `outbox` в event bus (transactional outbox, at-least-once).

## Requirements

### Requirement: Фоновая публикация событий из outbox

Система SHALL запускать фоновый outbox-воркер (Celery, broker — Valkey), который периодически забирает из таблицы `outbox` unpublish-нутые записи (`published_at IS NULL`, ORDER BY created_at, LIMIT batch), маппит `event_type` в доменный контракт из `shared/events.py`, публикует событие в event bus и помечает запись `published_at = NOW()`. Публикация и пометка — атомарно на строку: если публикация упала, запись остаётся unpublish-нутой и повторяется на следующем тике (at-least-once). Дубликаты допустимы — подписчики MUST быть идемпотентны.

#### Scenario: Успешная публикация

- **GIVEN** в outbox есть запись `UserRegisteredEvent` с `published_at = NULL`
- **WHEN** воркер выполняет тик
- **THEN** событие опубликовано в event bus
- **AND** запись помечена `published_at = NOW()`

#### Scenario: Падение публикации — повтор

- **GIVEN** публикация события упала (ошибка в обработчике или шине)
- **WHEN** воркер выполняет тик
- **THEN** запись остаётся с `published_at = NULL`
- **AND** на следующем тике публикация повторяется (at-least-once)

#### Scenario: Неизвестный event_type

- **GIVEN** в outbox есть запись с `event_type`, отсутствующим в реестре событий
- **WHEN** воркер выполняет тик
- **THEN** запись помечена `published_at = NOW()` (не залипает в цикле)
- **AND** событие не опубликовано, в лог записан warning

### Requirement: Настройка воркера через env

Система SHALL конфигурировать воркер через env: `OUTBOX_WORKER_INTERVAL` — период выборки unpublish-нутых событий в секундах (дефолт 5). Broker — URL Valkey из `valkey_url` (конфиг приложения).

#### Scenario: Период из env

- **GIVEN** задан `OUTBOX_WORKER_INTERVAL=10`
- **WHEN** воркер запускается
- **THEN** периодическая задача `publish_outbox_events` выполняется каждые 10 секунд