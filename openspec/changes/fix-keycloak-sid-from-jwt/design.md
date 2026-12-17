# Design

## Context

`auth_sessions.keycloak_sid` (UNIQUE, NOT NULL) — по спеке «sid из Keycloak (claim в JWT), связь с IdP-сессией». Сейчас Use Case `complete_registration` генерирует `uuid6.uuid7()` и пишет его — связь с Keycloak-сессией отсутствует (known limitation №4). Password grant (`keycloak.authenticate`) вызывается ПОСЛЕ транзакции БД (шаг 7), поэтому sid в момент записи недоступен.

## Goals / Non-Goals

**Goals:**
- `keycloak_sid` в auth_sessions = claim `sid` из access_token Keycloak (password grant)
- `KeycloakTokens.sid: str | None` — поле в контракте IdP
- Боевой `KeycloakAdapter` парсит sid из JWT; mock — фиксированный sid
- Тесты покрывают парсинг и новый порядок шагов

**Non-Goals:**
- Logout-инвалидация сессий (отдельный change)
- Refresh-токен в auth_sessions
- Миграция данных (production не развёрнут, старые записи — тестовые)

## Decisions

### 1. Контракт KeycloakTokens

**Решение:** `KeycloakTokens(sid: str | None)` — claim `sid` из access_token (password grant Keycloak всегда выдаёт access_token с sid; у refresh_token sid нет). Тип `str | None` — defensive: если claim отсутствует, Use Case вернёт Err(ProviderUnavailableError).

**Обоснование:** минимальное расширение контракта; `LoginResponse` (authz) НЕ расширяем — sid клиенту не нужен (ответ логина без изменений).

### 2. Парсинг sid в KeycloakAdapter

**Решение:** `jwt.decode(access_token, options={"verify_signature": False})["sid"]` — PyJWT, без проверки подписи. Access_token получен от Keycloak по TLS (token endpoint); подпись не проверяется, т.к. sid нужен для связи сессий, а не для аутентификации. Отсутствие/пустой sid → `sid=None` (Use Case обработает).

**Обоснование:** PyJWT — стандартная библиотека; verify_signature=False не создаёт уязвимости (токен не используется для auth-решений, только для извлечения claim связи).

### 3. Порядок шагов в CompleteRegistrationUseCase

**Решение:** password grant (`keycloak.authenticate`) переносится ПЕРЕД транзакцией UoW: 4. create_user+set_password → 5. password grant (tokens) → 6. транзакция UoW (users + auth_sessions + outbox) с `keycloak_sid=UUID(tokens.sid)` → 7. complete_session. Если sid отсутствует — Err(ProviderUnavailableError) (User уже создан в Keycloak, но БД не пишется; compensation не нужна — UserRegisteredEvent не создан).

**Обоснование:** sid нужен до записи auth_sessions; транзакция остаётся атомарной. При Err после create_user — пользователь остаётся в Keycloak (как и сейчас при сбое БД; компенсация delete_user срабатывает только на ошибке БД внутри UoW).

### 4. Mock-адаптер

**Решение:** `MOCK_TOKENS.sid = "11111111-1111-1111-1111-111111111111"` (тестовый UUID).

**Обоснование:** фиксированный sid для детерминированных тестов.

### 5. Тесты

**Решение:**
- `test_keycloak_adapter.py`: sid из JWT (новый тест), sid отсутствует → None
- `test_mock_adapter.py`: MOCK_TOKENS.sid
- `test_complete_registration_use_case.py`: порядок шагов (password grant до UoW), keycloak_sid из tokens.sid
- `test_registration_profile.py` (integration): sid пишется в auth_sessions (через mock-адаптер)

**Обоснование:** покрывают новую ветку и новый порядок.

## Risks / Trade-offs

**[Риск] User создаётся в Keycloak, но password grant падает → Err, БД не пишется** → **Принято:** тот же сценарий, что и сейчас при сбое БД; User остаётся в Keycloak (тестовый/боевой кейс — повторная регистрация через «email занят»); production-данные не затронуты.

**[Trade-off] sid=None → Err(ProviderUnavailableError)** → **Принято:** fail-closed; Keycloak всегда выдаёт sid в access_token (password grant), None — аномалия конфигурации IdP.

**[Риск] verify_signature=False** → **Принято:** токен получен от Keycloak по TLS, подпись не проверяется для claim связи; проверка подписи — отдельная задача (проверка JWT при каждом запросе — отдельный change).