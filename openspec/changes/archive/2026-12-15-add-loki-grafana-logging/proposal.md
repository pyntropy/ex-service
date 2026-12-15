# Proposal

## Why

Логи ex-service пишутся только в stdout (prod) и файл (dev) — централизованного сбора нет. При падении контейнера логи уходят вместе с ним; ИБ не может расследовать инциденты по логам; алерты на ошибки/деградацию отсутствуют. Это блокирующий пробел для эксплуатации боевого банка.

Документация (`docs/infrastructure/logging.md`) описывает целевую схему Loki + Grafana, но инфраструктура не заведена: в `docker-compose.yml` нет Loki, нет Grafana, нет logging driver для ex-service.

## What Changes

1. **Добавить в `docker-compose.yml`**: сервисы `loki` (порт 3100, только localhost), `grafana` (порт 3000), volume для Loki. ex-service пока не в compose (запускается вручную через uvicorn) — logging driver не настраивается, Loki принимает логи через Promtail (отдельный контейнер) или push API.

2. **Добавить обязательные поля в JSON-логи** (`service`, `env`): процессор в `configure_logging()`, который подмешивает `service="ex-service"` и `env=settings.app_env` в каждое событие. Это метки потока Loki (низкая кардинальность).

3. **Привязать `user_id`/`session_id` в авторизованной зоне**: в `core/security.py` (`get_current_user`) после валидации JWT делать `bind_contextvars(user_id=sub, session_id=sid)` — все события запроса автоматически несут `user_id`.

4. **Настроить Loki**: retention 30 дней, сжатие gzip, пример конфигурации для приёма логов из docker-контейнеров.

5. **Настроить Grafana**: datasource Loki, базовый дашборд (ошибки, latency), пример provision-конфигурации.

## Capabilities

### New Capabilities

- `observability/loki-integration`: приём и хранение логов ex-service в Loki, метки потока (service/env/level), LogQL-запросы для трассировки.
- `observability/grafana-dashboards`: визуализация логов и метрик в Grafana, дашборды для ИБ-расследований.

### Modified Capabilities

- `observability/logging`: добавить обязательные поля `service`, `env` в формат лога; привязка `user_id`/`session_id` в авторизованной зоне через contextvars.

## Impact

- **Код**: `src/app/core/logger.py` (processor для service/env), `src/app/core/security.py` (bind_contextvars для user_id).
- **Инфраструктура**: `docker-compose.yml` (локально — не трогаем, но опишем целевое состояние), новые конфиги Loki/Grafana в `docs/infrastructure/`.
- **Зависимости**: нет новых Python-пакетов (structlog уже есть).
- **Документация**: обновить `docs/infrastructure/logging.md` — раздел 7 «docker-compose: как должно быть» становится описанием текущей реализации.

## Out of Scope

- Logging driver для ex-service в docker-compose (сервис пока не в контейнере — запускается вручную).
- Alertmanager и алерты (отдельная задача, после Loki/Grafana).
- Rate-limit на логирование (опционально, не блокирует).
- Ротация `logs/app.log` в dev (низкий приоритет).
- regex-fallback для 13–15-значных счетов, паспорта без пробела, email (отдельная задача, раздел 6.3 документа).