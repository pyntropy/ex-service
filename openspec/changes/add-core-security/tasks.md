# Tasks

## 1. Зависимость python-jose

- [x] 1.1 Добавить `python-jose[cryptography]` в `src/pyproject.toml` (dependencies). Проверка: `uv sync` проходит, `uv run python -c "import jose"` работает.

## 2. core/security.py

- [x] 2.1 Создать `src/app/core/security.py`: классы ошибок (`SecurityError`, `TokenExpired`, `InvalidToken`, `InvalidAudience`, `InvalidIssuer`), dataclass `CurrentUser` (user_id, session_id), функция `get_current_user` (dependency FastAPI: извлечение Bearer-токена, валидация JWT через jose, извлечение sub/sid, bind_contextvars). Проверка: импорт `from app.core.security import get_current_user, CurrentUser` работает.
- [x] 2.2 Реализовать получение JWKS (Well-known endpoint → jwks_uri → публичные ключи по kid) с кэшем в памяти (TTL 5 мин, обновление при ошибке подписи). Проверка: unit-тест с mock-ключами — валидация успешна, при ротации ключа кэш обновляется.
- [x] 2.3 Реализовать валидацию JWT: подпись (RS256, публичный ключ), exp, aud (kc_client_id), iss (kc_url/realms/realm). Ошибки → Err-формат. Проверка: unit-тесты на каждый сценарий ошибки.

## 3. Unit-тесты

- [x] 3.1 Написать `src/tests/unit/test_security.py`: валидный токен (успех, user_id/session_id извлечены), просроченный токен (401), неверная подпись (401), неверный aud (401), неверный iss (401). Проверка: `uv run pytest tests/unit/test_security.py` проходит.
- [x] 3.2 Написать тест привязки user_id/session_id: после валидации JWT событие содержит user_id/session_id; публичный запрос — нет; контекст не протекает между запросами (RequestIdMiddleware сбрасывает). Проверка: `uv run pytest tests/unit/test_security.py -k context` проходит.

## 4. Интеграция (опционально, если есть авторизованный эндпоинт)

- [x] 4.1 Если есть авторизованный эндпоинт (например, `/api/v1/health` с Depends) — добавить `Depends(get_current_user)` и integration-тест. Проверка: `uv run pytest tests/integration` проходит. *(Пропустить, если авторизованных эндпоинтов нет — группа 4.)*

## Workflow follow-up

- Обновить `docs/infrastructure/deferred-user-id-logging.md`: отметить задачи 2.1/2.2 как выполненные, этап 2 закрыт.
- Delta-спека `observability/logging` (requirement «user_id и session_id в авторизованной зоне») — уже в main specs (синхронизировано в change `add-loki-grafana-logging`). Этот change её выполняет.
- Обновить `docs/infrastructure/logging.md` §2.3 — отметить, что `user_id` реализован.