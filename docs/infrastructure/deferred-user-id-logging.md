# Отложено: привязка user_id/session_id в логировании

**Дата:** 2026-12-15
**Статус:** закрыто (change `add-core-security`, 2026-12-15)
**Причина:** в проекте ещё нет `src/app/core/security.py` — авторизованная зона не реализована. JWT-проверка (`get_current_user`) появится отдельным change'ом; привязка `user_id`/`session_id` к логам невозможна без неё.
**Разрешено:** change `add-core-security` — реализован `core/security.py` с `get_current_user`, привязка `user_id`/`session_id` через `bind_contextvars`, unit-тесты.

---

## Что отложено

Из change `add-loki-grafana-logging` отложены задачи:

- **2.1** В `core/security.py` (`get_current_user`) после валидации JWT добавить `structlog.contextvars.bind_contextvars(user_id=sub, session_id=sid)`.
- **2.2** Unit-тест: авторизованный контекст → событие содержит `user_id`/`session_id`; неавторизованный → нет.

Также отложена delta-спека `observability/logging` (requirement «user_id и session_id в авторизованной зоне») — она не применяется к основной спеке, пока авторизованная зона не реализована.

## Что должно появиться первым

**`src/app/core/security.py`** — модуль проверки JWT. Минимальное содержимое:

1. `get_current_user` — dependency FastAPI: валидация JWT (подпись Keycloak, `exp`, `aud`, `iss`), извлечение claim `sub` (keycloak_user_id) и `sid` (keycloak_sid).
2. После успешной валидации — `structlog.contextvars.bind_contextvars(user_id=sub, session_id=sid)`.
3. Ошибки валидации → Err-формат (правило 5, RFC 7807), не `raise`.
4. Проверка сессии: `auth_sessions.status = active` (если таблица уже реализована) — покрывает «токен валиден, но пользователь разлогинен».

Зависимости: Keycloak-адаптер (уже есть: `infrastructure/keycloak/`), `auth_sessions` (если ещё не реализована — см. `docs/draft.md` §4.2).

## Порядок реализации (логирование → авторизация)

### Этап 1: логирование (этот change, `add-loki-grafana-logging`)

Выполняется сейчас:
- поля `service`/`env` в логах (задачи 1.1/1.2),
- Loki + Promtail + Grafana в docker-compose (задачи 3–5),
- очистка dev-файла при старте (задача 6.1),
- руководство администратора (задачи 7.1/7.2),
- интеграционная проверка (задача 8.1).

**Результат:** логи собираются централизованно, содержат `service`/`env`/`request_id`, видны в Grafana. `user_id` пока отсутствует — это нормально для этапа без авторизованной зоны.

### Этап 2: авторизация (отдельный change, после этапа 1) — ЗАКРЫТ

Реализовано в change `add-core-security` (2026-12-15):
- `core/security.py` с `get_current_user` (JWT-валидация),
- привязка `user_id`/`session_id` через `bind_contextvars` (отложенные задачи 2.1/2.2),
- delta-спека `observability/logging` (requirement про user_id) уже в main specs,
- тесты: авторизованный запрос содержит `user_id`, неавторизованный — нет, контекст не протекает.

**Результат:** в логах авторизованной зоны появляется `user_id` — ИБ может ответить на вопрос «кто совершил действие».

### Этап 3: капитальное покрытие событий (после этапа 2)

События `router_request_*`, `use_case_*`, `repo_query*`, `event_handler_*` (раздел 1.6 `docs/infrastructure/logging.md`) внедряются по мере реализации модулей. Каждый use_case и router обязан логировать вход/выход — правило ревью.

## Что ещё нужно (чек-лист для следующего change'а) — ВЫПОЛНЕНО

- [x] `src/app/core/security.py`: `get_current_user` (JWT-валидация, извлечение `sub`/`sid`).
- [x] `bind_contextvars(user_id, session_id)` после валидации JWT.
- [x] Unit-тесты: авторизованный/неавторизованный контекст, протечка между запросами.
- [ ] Проверка сессии через `auth_sessions` (если таблица реализована) — отложено до группы 1 плана (`docs/implementation-plan.md`).
- [x] Delta-спека `observability/logging` (requirement «user_id и session_id в авторизованной зоне») — в main specs.
- [x] Обновить `docs/infrastructure/logging.md` §2.3 — отметить, что `user_id` реализован.

## Ссылки

- Change: `openspec/changes/add-loki-grafana-logging/` (задачи 2.1/2.2 отложены).
- Design: `openspec/changes/add-loki-grafana-logging/design.md` D-4 (user_id через bind_contextvars).
- Документация: `docs/infrastructure/logging.md` §2.3 (поля авторизованной зоны).
- Черновик проекта: `docs/draft.md` §3.4.4 (проверка JWT в ex-service).