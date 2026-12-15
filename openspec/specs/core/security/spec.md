# core/security Specification

## Purpose

Валидация JWT-токенов Keycloak в ex-service и привязка user_id/session_id к логам авторизованной зоны.

## Requirements

### Requirement: get_current_user валидирует JWT Keycloak

Dependency `get_current_user` SHALL валидировать JWT-токен из заголовка `Authorization: Bearer <token>`: подпись (публичный ключ Keycloak), `exp` (не истёк), `aud` (клиент ex-service), `iss` (realm ex-service). Извлечение claim `sub` (keycloak_user_id) и `sid` (keycloak_sid).

#### Scenario: Валидный токен

- **WHEN** запрос приходит с валидным JWT (подпись, exp, aud, iss верны)
- **THEN** `get_current_user` возвращает user_id (sub) и session_id (sid), запрос продолжается

#### Scenario: Просроченный токен

- **WHEN** JWT имеет `exp` в прошлом
- **THEN** возвращается `401 token_expired`, лог-событие без user_id

#### Scenario: Неверная подпись

- **WHEN** подпись JWT не совпадает с публичным ключом Keycloak
- **THEN** возвращается `401 invalid_token`, лог-событие без user_id

#### Scenario: Неверный aud/iss

- **WHEN** `aud` или `iss` в JWT не совпадают с настройками ex-service
- **THEN** возвращается `401 invalid_token`, лог-событие без user_id

### Requirement: user_id и session_id в авторизованной зоне

После успешной валидации JWT каждое лог-событие запроса SHALL содержать поля `user_id` (claim `sub`) и `session_id` (claim `sid`). Значения привязываются через `structlog.contextvars.bind_contextvars` и доступны всем последующим событиям запроса (router, use_case, repository).

#### Scenario: Авторизованный запрос содержит user_id

- **WHEN** запрос проходит валидацию JWT и эмитит лог-событие внутри обработки
- **THEN** событие содержит `user_id` из claim `sub` и `session_id` из claim `sid`

#### Scenario: Публичный запрос не содержит user_id

- **WHEN** запрос к публичной ручке (без JWT) эмитит лог-событие
- **THEN** событие не содержит `user_id` (пользователь не идентифицирован)

#### Scenario: Контекст не протекает между запросами

- **WHEN** после авторизованного запроса выполняется неавторизованный запрос
- **THEN** событие второго запроса не содержит `user_id` (contextvar сброшен RequestIdMiddleware)

### Requirement: Ошибки валидации в Err-формате

Ошибки валидации JWT SHALL возвращаться в `Err`-формате (RFC 7807: `{"error": {"code": ..., "message": ...}}`), не через `raise` (правило 5, architecture.md).

#### Scenario: Ошибка мапится в HTTP-код

- **WHEN** `get_current_user` возвращает Err (token_expired, invalid_token)
- **THEN** router мапит Err в соответствующий HTTP-код (401) и RFC 7807-формат
