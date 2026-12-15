# Observability Loki Integration Specification

## Purpose

Приём, хранение и индексация структурированных логов ex-service в Loki: метки потока, retention, доступ к логам через LogQL для эксплуатации и ИБ-расследований.

## Requirements

### Requirement: Loki принимает JSON-логи ex-service

Loki SHALL принимать логи ex-service по HTTP push API и хранить их в формате, доступном для запросов LogQL. Каждый лог-событие от ex-service содержит JSON-объект с полями `timestamp`, `level`, `event`, `service`, `env`, `request_id` (см. `docs/infrastructure/logging.md` §2.2).

#### Scenario: Логи поступают в Loki

- **WHEN** ex-service генерирует лог-событие и отправляет его в Loki push API
- **THEN** событие сохраняется в Loki и доступно для запросов LogQL в течение retention-окна

### Requirement: Метки потока с низкой кардинальностью

В метки потока Loki SHALL попадать только `service`, `env`, `level` — поля с малым числом комбинаций. `request_id`, `user_id`, `path` НЕ являются метками потока и доступны только через фильтр `| json` в LogQL.

#### Scenario: Фильтрация по меткам

- **WHEN** выполняется запрос `{service="ex-service", level="error"}`
- **THEN** Loki возвращает только события с level=error, не сканируя полный текст логов

### Requirement: Retention логов 30 дней

Loki SHALL хранить логи не менее 30 дней с момента записи. По истечении retention-окна события SHALL удаляться автоматически.

#### Scenario: Истечение retention

- **WHEN** проходит 30 дней с момента записи лог-события
- **THEN** событие автоматически удаляется из хранилища Loki

### Requirement: Loki доступен только внутри сети

Loki API (порт 3100) SHALL быть доступен только внутри сети docker-compose (localhost или внутренняя сеть), не наружу. Доступ к Loki для разработки — через localhost.

#### Scenario: Попытка внешнего доступа

- **WHEN** выполняется запрос к Loki API с внешнего IP (не localhost, не внутренняя сеть docker)
- **THEN** соединение отклоняется (порт не проброшен наружу)

### Requirement: Логи не содержат ПДн

Логи НЕ SHALL содержать ПДн в открытом виде: маскирование ПДн выполняется в приложении (ex-service) до отправки логов (см. `observability/logging`, требование «ПДн и секреты маскируются в логах»). Loki — хранилище уже замаскированных логов.

#### Scenario: ПДн не попадают в Loki

- **WHEN** ex-service отправляет лог-событие с замаскированными полями ПДн
- **THEN** в Loki сохраняется событие без ПДн в открытом виде