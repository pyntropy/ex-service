# Proposal

## Why

В проекте нет `src/app/core/security.py` — авторизованная зона не реализована. Все последующие авторизованные ручки (`/authz/refresh`, `/authz/logout`, будущие ручек модулей) зависят от `get_current_user` (валидация JWT Keycloak). Без него:

- привязка `user_id`/`session_id` к логам невозможна (отложенные задачи 2.1/2.2 из `deferred-user-id-logging.md`);
- авторизованные эндпоинты не тестируются;
- delta-спека `observability/logging` (requirement «user_id и session_id в авторизованной зоне») не может быть применена.

## What Changes

- **Добавить `src/app/core/security.py`:**
  - `get_current_user` — FastAPI dependency: валидация JWT (подпись Keycloak, `exp`, `aud`, `iss`), извлечение claim `sub` (keycloak_user_id) и `sid` (keycloak_sid).
  - После успешной валидации — `structlog.contextvars.bind_contextvars(user_id=sub, session_id=sid)`.
  - Ошибки валидации → `Err`-формат (правило 5, RFC 7807), не `raise`.
  - Проверка сессии: `auth_sessions.status = active` (если таблица реализована) — пока отложено (группа 1 плана).
- **Зависимости:** `jose` или `pyjwt` для валидации JWT, Keycloak-адаптер (уже есть: `infrastructure/keycloak/`), настройки из `core/config.py` (KC_URL, realm, client_id).
- **Тесты:** unit-тесты на валидацию JWT (успех, просроченный токен, неверная подпись, неверный aud/iss), привязка user_id/session_id в логи, протечка контекста между запросами.

**Out of scope:** проверка сессии через `auth_sessions` (таблица появится в группе 1), авторизованные ручки (группа 4), ролевая модель (Q8 отложен).

## Capabilities

- **New:** `core/security` — валидация JWT и привязка user_id/session_id к логам.
- **Modified:** `observability/logging` — delta-спека «user_id и session_id в авторизованной зоне» (из change `add-loki-grafana-logging`) применяется к основной спеке.

## Impact

- **Affected specs:** `core/security` (новая), `observability/logging` (delta из архивного change).
- **Affected code:** `src/app/core/security.py` (новый), `src/tests/unit/test_security.py` (новый).
- **Зависимости:** `jose` или `pyjwt` (добавить в `pyproject.toml`).