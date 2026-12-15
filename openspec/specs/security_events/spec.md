# security_events Specification

## Purpose

Таблица `security_events` — append-only журнал вердиктов защиты (блокировки IP/учёток, риск-алерты). Только INSERT, UPDATE/DELETE запрещены.

## Requirements

### Requirement: таблица security_events содержит вердикт защиты

Таблица `security_events` SHALL содержать: `id` (UUID v7, PK), `created_at` (TIMESTAMPTZ), `event_type` (enum: `ip_blocked`, `account_locked`, `account_unlocked`, `ip_unblocked`, `risk_alert`), `subject_type` (enum: `ip`, `account`, `user`), `subject_hash` (bytea, HMAC-SHA256 субъекта), `ip_address` (inet, NOT NULL), `details` (jsonb: причина, порог, срабатывание).

**Порядок колонок:** id → даты (created_at) → данные (event_type, subject_type, subject_hash, ip_address, details).

**Append-only:** таблица только для INSERT. UPDATE/DELETE запрещены на уровне БД (триггер или приложение).

#### Scenario: Создание вердикта

- **WHEN** создаётся запись в `security_events` (например, блокировка IP)
- **THEN** запись сохраняется с UUID v7, `event_type=ip_blocked`, `ip_address` заполнен, `details` содержит причину

#### Scenario: Append-only

- **WHEN**尝试ется UPDATE или DELETE записи в `security_events`
- **THEN** операция запрещена (ошибка на уровне БД или приложения)

#### Scenario: HMAC хеш субъекта

- **WHEN** создаётся вердикт для субъекта (IP, учётка)
- **THEN** `subject_hash` содержит HMAC-SHA256 субъекта (не открытый IP/логин — защита ПДн)

### Requirement: репозиторий security_events только INSERT

Репозиторий `security_events` SHALL предоставлять только метод `create()`. Методы UPDATE/DELETE отсутствуют. Все запросы — через UoW.

#### Scenario: create сохраняет вердикт

- **WHEN** вызывается `repository.create(event_dto)` внутри UoW
- **THEN** вердикт сохраняется, commit происходит при `uow.commit()`

#### Scenario: нет методов UPDATE/DELETE

- **WHEN** проверяется репозиторий
- **THEN** методы update/delete отсутствуют (append-only)
