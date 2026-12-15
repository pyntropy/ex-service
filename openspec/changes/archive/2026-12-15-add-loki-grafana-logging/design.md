# Design

## Context

См. proposal.md — Why. Текущее состояние: ex-service пишет JSON-логи в stdout (prod) и файл (dev), маскирование ПДн работает, `request_id` через contextvars. Централизованного сбора нет: Loki/Grafana не заведены, полей `service`/`env`/`user_id` в логах нет.

Ограничения:
- ex-service локально запускается вручную (`uv run uvicorn`), не в контейнере — logging driver для него не настраивается.
- `docker-compose.yml` содержит только инфраструктуру (postgres, keycloak, valkey), сервис в нём отсутствует.
- Проект на `docs/infrastructure/logging.md` уже зафиксировал целевую схему (разделы 5, 7) — дизайн следует ей.

## Goals / Non-Goals

**Goals:**
- Loki принимает логи ex-service и хранит их с retention 30 дней.
- Grafana визуализирует логи: дашборд ошибок/latency, трассировка по request_id/user_id.
- Логи содержат обязательные поля `service`/`env` (метки потока Loki) и `user_id`/`session_id` (авторизованная зона).
- Доступ к Loki/Grafana изолирован (localhost/внутренняя сеть, не наружу).

**Non-Goals:**
- Logging driver для ex-service в docker-compose (сервис не в контейнере).
- Alertmanager и алерты (отдельная задача).
- Rate-limit на логирование, ротация dev-файла, regex-fallback для новых паттернов (отдельные задачи).
- Production-деплой Loki/Grafana (только локальная разработка и целевая схема).

## Decisions

### D-1: Способ доставки логов в Loki — Promtail (sidecar), а не push API

**Решение:** Promtail читает stdout docker-контейнеров (или файл `logs/app.log` в dev) и пушит в Loki.

**Почему не push API:** ломает архитектуру «приложение пишет в stdout, сборщик забирает»; требует изменений в коде приложения (HTTP-клиент, ретраи, буферизация); усложняет тестирование.

**Почему Promtail:** стандартный подход Loki-экосистемы; не трогает код приложения; работает и для контейнеров, и для файлов.

**Альтернативы:** syslog-драйвер Docker (сложнее настройка), filebeat (тяжелее, нужен для ELK).

### D-2: Метки потока Loki — только service/env/level

**Решение:** в метки потока идут только `service`, `env`, `level`. `request_id`, `user_id`, `path` — поля JSON, доступные через `| json` в LogQL.

**Почему:** правило низких кардинальностей Loki. Метки — часть индекса; `request_id` уникален на запрос → индекс раздувается на каждый запрос.

**Альтернативы:** все поля в метки (плохо для индекса), только service (теряется фильтрация по level/env).

### D-3: Поля service/env — processor в configure_logging()

**Решение:** добавить processor `add_service_env`, который подмешивает `service="ex-service"` и `env=settings.app_env` в event_dict до рендерера.

**Почему processor, а не bind_contextvars:** `configure_logging()` вызывается один раз при старте; processor гарантированно добавляет поля ко всем событиям (включая фоновые задачи и lifespan-события без request_id).

**Альтернативы:** bind_contextvars в lifespan (не покрывает события до configure_logging), кастомный JSONRenderer (сложнее тестировать).

### D-4: user_id/session_id — bind_contextvars в get_current_user()

**Решение:** после валидации JWT в `core/security.py` делать `structlog.contextvars.bind_contextvars(user_id=sub, session_id=sid)`.

**Почему:** `RequestIdMiddleware` уже вызывает `clear_contextvars()` на каждый запрос — контекст гарантированно сбрасывается. `bind_contextvars` в auth — единственная точка, где user_id становится известен.

**Альтернативы:** middleware для auth (дублирует логику security.py), проброс через параметры (ломает сигнатуры use_case).

### D-5: Grafana datasource — provision, не UI

**Решение:** Grafana настраивается через provision-файлы (`/etc/grafana/provisioning/datasources/loki.yaml`, `/etc/grafana/provisioning/dashboards/`).

**Почему:** воспроизводимость (контейнер стартует с готовым datasource и дашбордами), нет ручных действий после перезапуска.

**Альтернативы:** ручная настройка через UI (не воспроизводимо), Terraform (овер-инжиниринг для локальной разработки).

### D-6: Loki/Grafana в docker-compose — отдельный профиль

**Решение:** Loki и Grafana добавляются в `docker-compose.yml` под profile `logging` (или `observability`), чтобы не поднимать их при обычном `docker compose up -d`.

**Почему:** локальная разработка не обязана тянуть Loki/Grafana; профиль позволяет включать их только когда нужно (`docker compose --profile logging up -d`).

**Альтернативы:** всегда поднимать (лишние ресурсы), отдельные compose-файлы (сложнее переопределение).

## Risks / Trade-offs

- **[Promtail не видит stdout ручного запуска ex-service]** → В dev-режиме ex-service дублирует логи в `logs/app.log`; Promtail читает файл. В prod (контейнер) читает stdout через Docker API. Ручной запуск без файла — логи не собираются (принято, dev-режим).

- **[Loki без аутентификации]** → Порт 3100 только на localhost (127.0.0.1:3100), не наружу. В prod — внутренняя сеть docker + auth (отдельная задача). Риск: локальный процесс может пушить мусорные логи — приемлемо для dev.

- **[Grafana без SSO]** → Порт 3000 на localhost для разработки; в prod — VPN/SSO (отдельная задача). Риск: открытая Grafana в prod — митигируется обязательством «не выставлять в интернет».

- **[Retention 30 дней может не соответствовать требованиям ИБ]** → В `docs/draft.md` Q6 зафиксировано 90 дней для логов проекта. Решение: retention настраивается через env-переменную `LOKI_RETENTION_PERIOD`, дефолт 30 дней, можно переопределить. ИБ-требование уточнить при финализации.

## Migration Plan

1. Добавить processor `add_service_env` в `logger.py` — поля `service`/`env` появятся в логах сразу (обратная совместимость: старые логи не ломаются, новые содержат доп. поля).
2. Добавить `bind_contextvars` в `get_current_user()` — `user_id` появится в авторизованных событиях.
3. Добавить Loki/Grafana в `docker-compose.yml` под profile `logging`.
4. Настроить Promtail для чтения `logs/app.log` (dev) и stdout контейнеров (prod).
5. Provision Grafana: datasource Loki + дашборд ошибок/latency.
6. Проверить: `docker compose --profile logging up -d` → Examine logs в Grafana Explore.

**Rollback:** удалить profile `logging` из compose, откатить processor и bind_contextvars (поля исчезнут из логов, ничего не ломается).

## Open Questions

- Точный retention для ИБ: 30 дней (этот дизайн) или 90 дней (`docs/draft.md` Q6)? Влияет только на конфиг Loki, не на архитектуру — можно уточнить после реализации.
- Нужен ли auth для Loki API в prod (basic auth / mTLS)? Не блокирует этот change — в prod Loki всё равно за внутренней сетью.