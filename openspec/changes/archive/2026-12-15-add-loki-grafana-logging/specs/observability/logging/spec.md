# Spec Delta

## MODIFIED Requirements

### Requirement: Сервис пишет структурированные логи

Сервис SHALL писать структурированные логи (structlog) в формате JSON в stdout: каждое событие содержит поля `request_id`, `level`, `timestamp`, `event`, а также обязательные поля `service` (имя сервиса — `ex-service`) и `env` (окружение — `dev`/`prod`). Формат логов настраивается через переменную окружения `LOG_FORMAT`.

#### Scenario: JSON-лог в stdout

- **WHEN** выполняется любой запрос к сервису или эмитится лог-событие
- **THEN** в stdout выводится JSON-строка с полями `request_id`, `level`, `timestamp`, `event`, `service`, `env`

#### Scenario: Формат настраивается через env

- **WHEN** `LOG_FORMAT=console` выставлено в окружении
- **THEN** логи пишутся в человекочитаемом формате вместо JSON

#### Scenario: Поля service/env присутствуют в каждом событии

- **WHEN** эмитится любое лог-событие (в том числе фоновая задача без request_id)
- **THEN** событие содержит поля `service="ex-service"` и `env` со значением из `APP_ENV`

## ADDED Requirements

### Requirement: user_id и session_id в авторизованной зоне

В авторизованной зоне (после валидации JWT) каждое лог-событие запроса SHALL содержать поля `user_id` (claim `sub` из JWT) и `session_id` (claim `sid` из JWT). Значения привязываются к контексту логгера после успешной аутентификации и доступны всем последующим событиям запроса (router, use_case, repository, audit).

#### Scenario: Авторизованный запрос содержит user_id

- **WHEN** запрос проходит валидацию JWT и эмитит лог-событие внутри обработки
- **THEN** событие содержит `user_id` из claim `sub` и `session_id` из claim `sid`

#### Scenario: Публичный запрос не содержит user_id

- **WHEN** запрос к публичной ручке (без JWT) эмитит лог-событие
- **THEN** событие не содержит `user_id` (пользователь не идентифицирован)

#### Scenario: Контекст не протекает между запросами

- **WHEN** после авторизованного запроса выполняется неавторизованный запрос
- **THEN** событие второго запроса не содержит `user_id` (contextvar сброшен)