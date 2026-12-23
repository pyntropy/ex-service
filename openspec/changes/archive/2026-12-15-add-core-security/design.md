# Design

## Context

См. proposal.md — Why. Текущее состояние: `infrastructure/keycloak/keycloak_adapter.py` реализует password grant (authenticate), но JWT-валидация не реализована. Настройки Keycloak в `core/config.py`: `kc_url`, `kc_realm`, `kc_client_id`, `kc_client_secret`. `RequestIdMiddleware` вызывает `clear_contextvars()` на каждый запрос — контекст гарантированно сбрасывается.

Ограничения:
- JWT-валидация требует публичный ключ Keycloak (realm certificate) — нужно получить через admin API или из Well-known endpoint.
- Проверка сессии через `auth_sessions` отложена (таблица появится в группе 1 плана).
- Ролевая модель (Q8) отложена — не реализуем.

## Goals / Non-Goals

**Goals:**
- `get_current_user` — dependency FastAPI для валидации JWT Keycloak.
- Привязка `user_id`/`session_id` к логам через `bind_contextvars`.
- Ошибки валидации в Err-формате (RFC 7807), не raise.
- Unit-тесты: валидация JWT (успех, expired, неверная подпись, неверный aud/iss), привязка user_id, протечка контекста.

**Non-Goals:**
- Проверка сессии через `auth_sessions` (таблица — группа 1).
- Авторизованные ручки (группа 4).
- Ролевая модель (Q8 отложен).
- Refresh-ротация, logout (группа 4).

## Decisions

### D-1: Библиотека для JWT — `python-jose` (jose)

**Решение:** использовать `python-jose` (jose.jwt) для валидации JWT.

**Почему:** стандарт для JWT в Python, поддерживает RS256 (подпись Keycloak), проверка exp/aud/iss из коробки. Альтернативы: `pyjwt` (тоже ок, но jose более популярен в FastAPI-экосистеме).

**Альтернативы:** pyjwt (аналогично), самописная валидация (овер-инжиниринг).

### D-2: Получение публичного ключа Keycloak — Well-known endpoint

**Решение:** получать публичный ключ через `GET {KC_URL}/realms/{KC_REALM}/.well-known/openid-configuration` → `jwks_uri` → `GET {jwks_uri}` → извлекать публичный ключ по `kid` из заголовка JWT.

**Почему:** стандартный OIDC-механизм, не требует admin API, ключ кэшируется (обновляется при rotation).

**Альтернативы:** admin API `/admin/realms/{realm}/keys` (требует service-account токен), жёстко прописанный ключ в env (хрупко при rotation).

### D-3: Кэширование JWKS — в памяти, TTL 5 минут

**Решение:** кэшировать JWKS (public keys) в памяти с TTL 5 минут. Обновлять при истечении или при ошибке валидации подписи (key rotation).

**Почему:** не делать HTTP-запрос на каждый запрос; rotation ключей Keycloak редкая, TTL 5 мин достаточен.

**Альтернативы:** кэш в Valkey (лишняя зависимость), без кэша (лишние HTTP-запросы).

### D-4: Ошибки валидации — Err-формат, маппинг в router

**Решение:** `get_current_user` возвращает `Result[CurrentUser, SecurityError]`. Ошибки: `TokenExpired`, `InvalidToken`, `InvalidAudience`, `InvalidIssuer`. Router мапит Err в HTTP-код через `_map_security_error`.

**Почему:** правило 5 (architecture.md): ожидаемые ошибки — Err, не raise. RFC 7807-формат.

### D-5: user_id/session_id — bind_contextvars после валидации

**Решение:** после успешной валидации JWT в `get_current_user` делать `structlog.contextvars.bind_contextvars(user_id=sub, session_id=sid)`.

**Почему:** `RequestIdMiddleware` уже вызывает `clear_contextvars()` на каждый запрос — контекст гарантированно сбрасывается. `bind_contextvars` в auth — единственная точка, где user_id становится известен.

**Альтернативы:** middleware для auth (дублирует логику security.py), проброс через параметры (ломает сигнатуры use_case).

## Risks / Trade-offs

- **[Keycloak недоступен при获取 JWKS]** → Кэшированный JWKS продолжает работать до истечения TTL. Если JWKS никогда не получен — `503 provider_unavailable`. Acceptable для dev.

- **[Key rotation во время запроса]** → Если ключ ротирован, а кэш устарел — ошибка валидации подписи. Митигация: при ошибке подписи принудительно обновить JWKS (retry). Acceptable для банка (редкая ротация).

- **[JWKS в памяти при нескольких worker'ах]** → Каждый uvicorn worker кэширует JWKS отдельно. Acceptable для dev (1 worker); в prod — общий кэш в Valkey (отдельный change).

## Migration Plan

1. Добавить `python-jose` в `pyproject.toml` (`uv add python-jose[cryptography]`).
2. Создать `src/app/core/security.py` с `get_current_user`, `CurrentUser`, ошибками.
3. Добавить unit-тесты `src/tests/unit/test_security.py`.
4. Проверить: `uv run pytest tests/unit/test_security.py`, `ruff`, `pyright`.

**Rollback:** удалить `security.py` и тесты, откатить `pyproject.toml` (ничего не ломается — dependency не используется в другом коде).

## Open Questions

- Нужен ли service-account клиент для получения JWKS? Нет — Well-known endpoint публичный, не требует auth.
- Как тестировать JWT-валидацию без реального Keycloak? Mock-ключи (сгенерировать RSA-пару в тестах), подписать токен приватным ключом, проверить валидацию публичным.