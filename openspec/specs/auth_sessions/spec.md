# auth_sessions Specification

## Purpose

Таблица `auth_sessions` — журнал активных сессий пользователей (Keycloak ↔ ex-service), управление жизненным циклом сессии.

## Requirements

### Requirement: таблица auth_sessions содержит сессию пользователя

Таблица `auth_sessions` SHALL содержать: `id` (UUID v7, PK), таймстемпы (`created_at`, `updated_at`, `ended_at`), `user_id` (UUID, FK → `users.id`, NOT NULL), `keycloak_sid` (UUID, UNIQUE, NOT NULL), `device_info` (jsonb: user_agent, ip_address, os, browser, device_type), `status` (enum: `active`, `expired`, `revoked`), `last_activity_at` (TIMESTAMPTZ), `expires_at` (TIMESTAMPTZ).

**Порядок колонок:** id → даты (created_at, updated_at, ended_at) → данные (user_id, keycloak_sid, device_info) → статус → таймстемпы активности (last_activity_at, expires_at).

#### Scenario: Создание сессии

- **WHEN** создаётся запись в `auth_sessions` после успешного входа
- **THEN** запись сохраняется с UUID v7, `status=active`, `expires_at=created_at + 24h`, таймстемпами

#### Scenario: Уникальность keycloak_sid

- **WHEN** создаётся вторая сессия с тем же `keycloak_sid`
- **THEN** возникает нарушение UNIQUE constraint

#### Scenario: FK на users

- **WHEN** создаётся сессия с `user_id`, которого нет в `users`
- **THEN** возникает нарушение FK constraint

#### Scenario: Закрытие сессии

- **WHEN** сессия закрывается (logout, revoke, истечение)
- **THEN** `status` меняется на `expired`/`revoked`, `ended_at` заполняется

### Requirement: репозиторий auth_sessions выполняет CRUD

Репозиторий `auth_sessions` SHALL предоставлять методы: `create()`, `get_by_id()`, `get_by_keycloak_sid()`, `get_active_by_user_id()`, `update_last_activity()`, `close_session()`. Все запросы — через UoW.

#### Scenario: create сохраняет сессию

- **WHEN** вызывается `repository.create(session_dto)` внутри UoW
- **THEN** сессия сохраняется, commit происходит при `uow.commit()`

#### Scenario: get_by_keycloak_sid находит сессию

- **WHEN** вызывается `repository.get_by_keycloak_sid(sid)`
- **THEN** возвращается сессия с этим `keycloak_sid` или None

#### Scenario: update_last_activity обновляет таймстемп

- **WHEN** вызывается `repository.update_last_activity(session_id)`
- **THEN** `last_activity_at` обновляется (не чаще раза в N минут)

#### Scenario: close_session закрывает сессию

- **WHEN** вызывается `repository.close_session(session_id, status="revoked")`
- **THEN** `status` и `ended_at` обновляются
