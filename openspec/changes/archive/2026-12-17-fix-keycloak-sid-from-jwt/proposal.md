# Proposal

## Why

В `auth_sessions.keycloak_sid` записывается UUID v7, сгенерированный приложением, а не sid Keycloak-сессии (known limitation №4 в `docs/API/registration/profile.md`). Спека `auth_sessions` требует `keycloak_sid` = «sid из Keycloak (claim в JWT), связь с IdP-сессией» — сейчас связь с IdP-сессией отсутствует: logout/инвалидация сессии Keycloak не отражается в БД.

## What Changes

- `KeycloakTokens` (authz/ports.py): поле `sid: str | None` — claim `sid` из access_token (password grant)
- `KeycloakAdapter` (боевой): парсит `sid` из JWT access_token (PyJWT, без проверки подписи — claim нужен для связи, а не для auth; access_token получен от Keycloak по TLS)
- `MockKeycloakAdapter`: фиксированный `sid` (тестовый UUID)
- `CompleteRegistrationUseCase`: шаблон шага 5 → порядок меняется: password grant (шаг 7) переносится ПЕРЕД транзакцией UoW (шаг 5); `keycloak_sid` пишется из `tokens.sid` (UUID из claim; None → Err ProviderUnavailableError)
- Компенсация: при сбое БД после password grant — refresh-токен не аннулируется (best-effort delete_user остаётся)
- Зависимость: `pyjwt>=2.8`
- Тесты: unit (keycloak_adapter sid из JWT, mock-адаптер, complete_registration порядок), integration (profile — sid в ответе)

## Capabilities

### New Capabilities

(нет — изменение существующего поведения)

### Modified Capabilities

- `authz/login`: `KeycloakTokens` содержит `sid` (claim из JWT); ответ логина не меняется (sid не отдаётся клиенту)
- `registration/profile`: `keycloak_sid` в auth_sessions берётся из access_token (sid Keycloak-сессии), а не генерируется приложением

## Impact

- **Код:** `src/app/modules/authz/ports.py`, `src/app/infrastructure/keycloak/keycloak_adapter.py`, `src/app/infrastructure/keycloak/mock_adapter.py`, `src/app/modules/registration/use_cases/complete_registration.py`
- **Зависимость:** `pyjwt>=2.8` (JWT-парсинг без верификации подписи)
- **Тесты:** `tests/unit/infrastructure/test_keycloak_adapter.py`, `test_mock_adapter.py`, `tests/unit/modules/registration/test_complete_registration_use_case.py`, `tests/integration/test_registration_profile.py`, `test_authz_login.py`
- **Спеки:** `docs/API/registration/profile.md` (шаг 5/7 — порядок, раздел «Расхождения» — пункт 4 закрыт), `openspec/specs/registration/profile/spec.md`, `openspec/specs/authz/login/spec.md` (синк при архивации)
- **Out-of-scope:** logout-инвалидация сессий, refresh-токен в auth_sessions, миграция данных (production не развёрнут)