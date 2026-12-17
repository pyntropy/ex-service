# Observability Grafana Dashboards Specification

## Purpose

Визуализация логов и метрик ex-service в Grafana: datasource Loki, дашборды для мониторинга ошибок, latency и ИБ-расследований по user_id/request_id.

## Requirements

### Requirement: Grafana подключена к Loki как datasource

Grafana SHALL использовать Loki как datasource для запросов логов. Datasource настраивается через provision-конфигурацию (автоматически при старте контейнера), не вручную через UI.

#### Scenario: Datasource доступен после старта

- **WHEN** контейнер Grafana запущен и provision-конфигурация загружена
- **THEN** в UI Grafana доступен datasource Loki с URL внутри сети docker-compose

### Requirement: Дашборд ошибок и latency

Grafana SHALL предоставлять дашборд с метриками: количество ошибок (level=error) по времени, суммарная длительность запросов (duration_ms) по endpoint'ам, распределение status-кодов HTTP.

#### Scenario: Просмотр ошибок за последний час

- **WHEN** пользователь открывает дашборд «Ошибки» в Grafana
- **THEN** отображается график количества событий level=error за последние 60 минут

### Requirement: Трассировка по request_id и user_id

Grafana SHALL предоставлять интерфейс для поиска логов по `request_id` (трассировка запроса) и `user_id` (все действия пользователя) через Explore с LogQL-фильтрами `| json | request_id="..."` и `| json | user_id="..."`.

#### Scenario: Расследование по request_id

- **WHEN** ИБ-аналитик вводит request_id в поле поиска Explore
- **THEN** Grafana показывает все лог-события этого запроса (router → use_case → repo → response)

### Requirement: Grafana доступна только по VPN/SSO

Grafana (порт 3000) SHALL быть доступна только через VPN или SSO-прокси, не выставляться напрямую в интернет. В docker-compose порт публикуется на localhost (127.0.0.1:3000) для локальной разработки.

#### Scenario: Доступ к Grafana извне

- **WHEN** выполняется запрос к Grafana с внешнего IP (не VPN, не localhost)
- **THEN** соединение отклоняется или требует аутентификации через SSO