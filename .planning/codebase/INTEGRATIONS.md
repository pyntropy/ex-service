---
last_mapped_commit: 75f72ea0b6bee39c32b04a7d9290fdd005083204
last_mapped_at: 2026-12-09
---
# External Integrations

**Analysis Date:** 2026-12-09

> Статус: greenfield. Реализованных в коде интеграций нет (`src/app/main.py` — только health-эндпоинт). Задействованы локальные сервисы из `docker-compose.yml` и зафиксированы в бизнес-описание проекта (скоро будет в `.planning/PROJECT.md`) как целевые.

## APIs & External Services

**Банковская система (АБС):**
- Источник истины по продуктам: заявки, статусы продуктов, входящие документы/выгрузки. Кабинет не проводит операции (не ДБО).
  - SDK/Client: не реализован; целевой адаптер `src/app/infrastructure/abs_bank/mock_abs_adapter.py` (+ боевой) по `.planning/architecture.md`
  - Auth: не определён

**КриптоПро / УКЭП:**
- Подписание документов и заявок (усиленная КЭП).
  - SDK/Client: не реализован; целевой адаптер `src/app/infrastructure/crypto/cryptopro_adapter.py` + mock-адаптер
  - Auth: не определён

**S3/MinIO:**
- Хранение документов (файлы, формируемые формы).
  - SDK/Client: не реализован; целевой порт `FileStoragePort` (`src/app/core/ports.py`) и адаптеры `src/app/infrastructure/storage/`
  - Auth: не определён

**Kafka:**
- Событийный обмен внутри компании с другими сервисами; рассматривается как брокер для Celery. Внешних потребителей событий нет.
  - SDK/Client: не реализован; целевой `MessageBrokerPort` и адаптеры `src/app/infrastructure/brokers/`
  - Auth: не определён

**Гос-системы (СМЭВ, ФНС):**
- Вне MVP: верификация анкеты юрлица выполняется вручную сотрудником банка (бизнес-описание проекта (скоро будет в `.planning/PROJECT.md`)).

## Data Storage

**Databases:**
- PostgreSQL 17 (`postgres:17-alpine` в `docker-compose.yml`, контейнер `ex-postgres`)
  - Connection: `EX_DB_URL` (дефолт `postgresql+asyncpg://...@localhost:15432/ex_service`, `src/.env.example`)
  - Client: SQLAlchemy 2.0 async (`sqlalchemy[asyncio]` + asyncpg), запросы только в repository-слое; миграции — Alembic
  - Порт хоста: 15432 (обходного конфликта с локальным 5432)

**File Storage:**
- Целевая: S3/MinIO (адаптеры в `src/app/infrastructure/storage/`); в compose сервис пока не поднят.

**Caching:**
- Valkey 8 (`valkey/valkey:8` в `docker-compose.yml`, порт хоста 16379, AOF + пароль)
  - Connection: `VALKEY_URL` (`redis://:valkey_dev@localhost:16379/0`, `src/.env.example`)
  - Назначение: кэш / брокер Celery; веб-админка `valkey-admin` на 18081

## Authentication & Identity

**Auth Provider:**
- Keycloak (IdP: аутентификация клиентов кабинета; `quay.io/keycloak/keycloak:latest` в `docker-compose.yml`, `start-dev`, порт хоста 18080)
  - Отдельный инстанс Postgres для Keycloak (`keycloak-postgres`, том `kc-pg-data`)
  - Realm: `ex-bank` (`KC_ISSUER=http://localhost:18080/realms/ex-bank`)
  - Client: `ex-service` (`KC_CLIENT_ID`, `KC_CLIENT_SECRET`)
  - Implementation (целевая): JWT-проверка в `src/app/core/security.py`, текущий пользователь через `Depends` (см. `AGENTS.md` §12); кода ещё нет

## Monitoring & Observability

**Error Tracking:**
- Not detected

**Logs:**
- Целевое: structlog + маскирование ПДн (ФИО, паспорт, счета) — `src/app/core/logger.py` по `AGENTS.md` §12 и `.planning/architecture.md`; кода ещё нет. Аудит критичных операций — модуль `audit/` (append-only `audit_logs`)

## CI/CD & Deployment

**Hosting:**
- Не определено (greenfield; `AGENTS.md`: боевое окружение с первого коммита, реальный деплой)

**CI Pipeline:**
- None (`AGENTS.md`: «CI пока нет»)

## Environment Configuration

**Required env vars (из `src/.env.example`, дефолты = `docker-compose.yml`):**
- `EX_DB_URL` — строка подключения к Postgres сервиса (asyncpg)
- `VALKEY_URL` — Redis-совместимый URL Valkey
- `KC_ISSUER` — issuer Keycloak realm `ex-bank`
- `KC_CLIENT_ID` — клиент Keycloak `ex-service`
- `KC_CLIENT_SECRET` — секрет клиента Keycloak (в `.env.example` пустой)
- Compose-переменные: `EX_DB_NAME/USER/PASSWORD/PORT`, `KC_DB_*`, `KC_ADMIN_USER/PASSWORD`, `KC_PORT`, `VALKEY_PASSWORD`, `VALKEY_PORT`, `VALKEY_ADMIN_PORT`

**Secrets location:**
- `src/.env` — gitignore-ится (`.gitignore`); файл примера `src/.env.example` закоммичен. Секреты Keycloak/Valkey в dev-режиме — дефолты compose (`keycloak_dev`, `valkey_dev`, `admin_dev`)

## Webhooks & Callbacks

**Incoming:**
- Not detected (входящие статусы из АБС планируются через `src/app/modules/documents/consumers.py` — по `.planning/architecture.md`)

**Outgoing:**
- Доменные события публикуются в event_bus строго после `uow.commit()` (transactional outbox, `AGENTS.md` §4); контракты — `src/app/shared/events.py`. Код не реализован.

---

*Integration audit: 2026-12-09*
