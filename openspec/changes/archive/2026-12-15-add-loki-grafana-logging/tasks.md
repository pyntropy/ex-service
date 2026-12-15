# Tasks

## 1. Поля service/env в логах (код)

- [x] 1.1 Добавить processor `add_service_env` в `src/app/core/logger.py`: подмешивает `service="ex-service"` и `env=settings.app_env` в event_dict; подключить в `_build_processors()` до `mask_sensitive`. Проверка: unit-тест — событие содержит поля `service` и `env` при любом вызове логгера.
- [x] 1.2 Написать unit-тест на processor: событие с разными типами (обычный вызов, фоновая задача без request_id, lifespan-событие) содержит `service`/`env`. Проверка: `uv run pytest tests/unit -k service_env` проходит.

## 3. Loki в docker-compose (инфраструктура)

- [x] 3.1 Создать `docker/loki/config.yml`: приём логов по HTTP, retention 30 дней (через env `LOKI_RETENTION_PERIOD`), сжатие gzip. Проверка: `docker compose --profile logging config` валиден.
- [x] 3.2 Добавить сервис `loki` в `docker-compose.yml` под profile `logging`: image `grafana/loki:3.x`, порт `127.0.0.1:3100:3100`, volume `loki-data`, healthcheck `/ready`. Проверка: `docker compose --profile logging up -d loki` → контейнер healthy, `curl http://localhost:3100/ready` → 200.

## 4. Promtail для сбора логов (инфраструктура)

- [x] 4.1 Создать `docker/promtail/config.yml`: в dev читает файл `src/logs/app.log`, в prod — stdout docker-контейнеров; пуш в Loki с метками `service=ex-service`, `env`. Проверка: конфиг валиден (`promtail -config.file=... -check` или запуск контейнера). *(Примечание: docker_sd_configs требует примонтированный /var/run/docker.sock — для prod-режима, в dev работает file-таргет.)*
- [x] 4.2 Добавить сервис `promtail` в `docker-compose.yml` под profile `logging`: image `grafana/promtail`, volume на `src/logs` (ro), зависит от loki. Проверка: `docker compose --profile logging up -d promtail` → контейнер healthy, логи в Loki появляются (запрос `{service="ex-service"}` в Loki API).

## 5. Grafana в docker-compose (инфраструктура)

- [x] 5.1 Создать `docker/grafana/provisioning/datasources/loki.yaml`: datasource Loki с URL `http://loki:3100`. Проверка: файл валиден, Grafana стартует с datasource.
- [x] 5.2 Создать `docker/grafana/provisioning/dashboards/` с базовым дашбордом «Ошибки и latency»: логи level=error по времени, duration_ms по endpoint'ам, распределение status-кодов. Проверка: дашборд виден в UI после старта Grafana.
- [x] 5.3 Добавить сервис `grafana` в `docker-compose.yml` под profile `logging`: image `grafana/grafana:11.x`, порт `${GRAFANA_PORT:-127.0.0.1:3000}:3000`, volumes на provisioning, зависит от loki. Проверка: `docker compose --profile logging up -d` → Grafana доступна на localhost:3000, datasource Loki работает (Explore → запрос `{service="ex-service"}`).

## 6. Очистка dev-файла при старте (код)

- [x] 6.1 В `_FileLogger` (или в `configure_logging()` для dev-режима) очищать `logs/app.log` при старте сервиса: файл пересоздаётся (truncate), чтобы не расти бесконечно между запусками. Проверка: unit-тест — после инициализации логгера файл пустой/создан заново; ручной прогон: два запуска подряд → файл содержит только события второго запуска.

## 7. Руководство администратора (документация)

- [x] 7.1 Создать `docs/admin/startup.md` — инструкция «Как поднять сервис»: prerequisites (Docker, uv), `docker compose up -d` (инфраструктура), `docker compose --profile logging up -d` (лог-стек), запуск ex-service (`uv run uvicorn app.main:app` из `src/`), проверка живости (`curl localhost:8000/api/v1/health`), переменные из `.env`. Проверка: инструкция воспроизводима — Follow от чистого репозитория до работающего сервиса с логами в Grafana.
- [x] 7.2 Создать `docs/admin/logs-viewing.md` — инструкция «Как смотреть логи»: где живут логи (stdout, `logs/app.log`, Loki), хосты и порты (Grafana `localhost:3000`, Loki `localhost:3100`), логин/пароль Grafana (admin/admin_dev, где задан, как сменить), примеры LogQL-запросов из `docs/infrastructure/logging.md` §5.4 (ошибки, трассировка по request_id/user_id), что делать при инциденте (порядок: Grafana → security_events → auth_sessions). Проверка: инструкция воспроизводима — админ без знания кода находит логи запроса по request_id.

## 8. Интеграционная проверка (сквозной тест)

- [x] 8.1 Запустить полный стек: `docker compose --profile logging up -d`, отправить запрос к ex-service (`curl localhost:8000/api/v1/health`), проверить что логи с полями `service`/`env`/`request_id` появляются в Grafana Explore. Проверка: ручной сценарий + скриншот/лог запроса в Loki API (`curl 'http://localhost:3100/loki/api/v1/query?query={service="ex-service"}'`).

## Workflow follow-up

- **Отложено (см. `docs/infrastructure/deferred-user-id-logging.md`):** задачи 2.1/2.2 (user_id/session_id через bind_contextvars в auth) — отложены до реализации `core/security.py` (авторизованная зона). Delta-спека `observability/logging` (requirement про user_id) не применяется к основной спеке до этого change'а.
- Обновить `docs/infrastructure/logging.md`: раздел 7 «docker-compose: как должно быть» → «как есть» (profile logging, Promtail, provision); отметить выполненные пункты плана работ (раздел 8).
- Обновить `docs/draft.md` §6.4 (логирование и аудит) — ссылка на новую capability `observability/loki-integration`.
- После архивации change: specs `observability/loki-integration` и `observability/grafana-dashboards` попадут в `openspec/specs/`; delta `observability/logging` применится к основной спеке (кроме requirement про user_id — он отложен).