# Tasks

## 1. Ядро и зависимости (bootstrap)

- [x] 1.1 Перенести `httpx` из dev-группы в основные зависимости `src/pyproject.toml`; проверить: `uv sync --group dev` из `src/` проходит без ошибок.
- [x] 1.2 Создать `src/app/core/result.py` — минимальный `Result[T, E]` (`Ok`/`Err`, `is_ok`/`is_err`, `value`/`error`, без map/and_then); unit-тест `src/tests/unit/test_result.py` (Ok/Err, доступ к полям, ошибка доступа к чужому значению) — `uv run pytest tests/unit/test_result.py`.
- [x] 1.3 Создать `src/app/core/registry.py` — `ModuleRegistry` с `register_contract`/`resolve` (resolve не возвращает None: при отсутствии регистрации — ошибка); unit-тест `src/tests/unit/test_registry.py` (регистрация+резолв, resolve без регистрации бросает) — `uv run pytest tests/unit/test_registry.py`.
- [x] 1.4 Добавить в `src/app/core/config.py` поля `auth_provider`, `kc_url`, `kc_realm`, `kc_client_id`, `kc_client_secret` с дефолтами из design D-8; обновить `src/.env.example` (раскомментировать `KC_URL`/`KC_REALM`, добавить `KC_CLIENT_ID`, `KC_CLIENT_SECRET`, `AUTH_PROVIDER`); дополнить `src/tests/unit/test_config.py` проверкой новых дефолтов — `uv run pytest tests/unit/test_config.py`.

## 2. Модуль authz: порт, ошибки, DTO, Use Case

- [x] 2.1 Создать `src/app/modules/authz/ports.py` (`KeycloakPort` Protocol + `KeycloakTokens`), `errors.py` (`InvalidCredentials`, `ProviderUnavailable`), `schemas.py` (`LoginRequest`: обязательные непустые `login`/`password`; `LoginResponse`); проверить: mypy/ruff-чистота (`uv run ruff check app/modules/authz`), импорт без циклов.
- [x] 2.2 Реализовать `src/app/modules/authz/use_cases/login.py` — `LoginUseCase(keycloak: KeycloakPort).execute(dto) -> Result[LoginResponse-значения, AuthzError]`; unit-тесты `src/tests/unit/modules/authz/test_login_use_case.py`: успех, `Err(InvalidCredentials)`, `Err(ProviderUnavailable)`, пароль не попадает в логи (капчур structlog-хендлера) — `uv run pytest tests/unit/modules/authz`.

## 3. Адаптеры Keycloak

- [x] 3.1 Реализовать `src/app/infrastructure/keycloak/keycloak_adapter.py` — password grant на `{KC_URL}/realms/{KC_REALM}/protocol/openid-connect/token` (form: `grant_type`, `client_id`, `username`, `password`, опциональный `client_secret`), таймаут; маппинг: 200 → Ok, `invalid_grant` → `Err(InvalidCredentials)`, сеть/таймаут/5xx → `Err(ProviderUnavailable)`; unit-тесты через `httpx.MockTransport` (успех, 400 invalid_grant, таймаут) — `uv run pytest tests/unit/infrastructure`.
- [x] 3.2 Реализовать `src/app/infrastructure/keycloak/mock_adapter.py` — фиксированный валидный профиль учёток, остальное `Err(InvalidCredentials)`; unit-тест на валидный/невалидный профиль — `uv run pytest tests/unit/infrastructure`.

## 4. Публичный API, роутер и wiring

- [x] 4.1 Создать `src/app/modules/authz/public_api.py` — `AuthzPublicApiProtocol` (async `login`), класс `AuthzPublicApi` (инжект `KeycloakPort` через конструктор), фабрика `create_authz_public_api(port)`; unit-тест на делегирование use-case и соответствие протоколу — `uv run pytest tests/unit/modules/authz`.
- [x] 4.2 Создать `src/app/modules/authz/router.py` — `POST /api/v1/authz/login` (тег authz), резолв контракта через `module_registry.resolve(AuthzPublicApiProtocol)`, `_map_error`: `InvalidCredentials` → 401 `invalid_credentials`, `ProviderUnavailable` → 503 `provider_unavailable`, тело `{"error": {"code", "message"}}`; создать `src/app/modules/authz/README.md` (публичные методы, зависимости, заметка об отсутствии models/repository по D-6).
- [x] 4.3 Доработать `src/app/main.py`: `discover_modules()` (скан `app/modules/*`: импорт `public_api.py`/`event_handlers.py` при наличии) и `discover_routers()` (подключение `router.py` каждого модуля); wiring — построение адаптера по `settings.auth_provider`, `create_authz_public_api(port)`, `register_contract`; глобальный `@app.exception_handler(Exception)` → 500 `{"error": {...}}` без деталей; проверить: `uv run uvicorn app.main:app` стартует, `GET /api/v1/health` и `POST /api/v1/authz/login` видны в OpenAPI.
- [x] 4.4 Обновить `.planning/architecture.md`: добавить `keycloak/` в целевую структуру `infrastructure/`; проверить: в дереве `infrastructure/` этого файла есть строка `keycloak/`.

## 5. Интеграционная проверка

- [x] 5.1 Написать `src/tests/integration/test_authz_login.py` (httpx `AsyncClient`, `AUTH_PROVIDER=mock`): успех 200 с полным телом токенов, неверный пароль → 401 `invalid_credentials`, пустые поля → 422 (сценарии из `specs/authz/login/spec.md`); проверить: `uv run pytest tests/integration/test_authz_login.py`.
- [x] 5.2 Прогнать полный набор: `uv run pytest` и `uv run ruff check app tests && uv run ruff format --check app tests` — всё зелёное.
- [x] 5.3 Ручной smoke против реального Keycloak (эксплуатационная проверка, не блокирует archive): поднять `docker compose up -d`, создать в realm `ex-bank` confidential-клиент с Direct Access Grants и тестового пользователя, выполнить `curl -X POST localhost:18080/...`-эквивалент через сервис (`AUTH_PROVIDER=keycloak`) — получить 200 с токенами; результат зафиксировать в README модуля.

## 6. Postman-коллекция

- [x] 6.1 Создать Postman-коллекцию `postman/authz/login/` в формате **v3.0.0** (YAML, формат Postman v12; v2.1 JSON отвергнут — Local Mode его не поддерживает): `.resources/definition.yaml` (метаданные + переменная `BASE_URL`, дефолт `http://localhost:8000`), `login.request.yaml` (`POST {{BASE_URL}}/api/v1/authz/login`, JSON-тело `{"login", "password"}`, `Content-Type: application/json`), примеры ответов 200/401/422/503 (D-11); регистрация в корневом `.postman/resources.yaml` через `localResources`; проверить: `postman collection lint postman/authz/login` без ошибок и `postman collection run postman/authz/login` против запущенного сервиса — 200.

## Workflow follow-up

- После ревью — apply этого change и архивация (`openspec archive add-authz-keycloak-login`) с синком spec в `openspec/specs/authz/login/`.
- Будущие changes: `core/security.py` (валидация JWT, `get_current_user`), refresh/logout, аудит-события входа при появлении модуля `audit/`, контракты import-linter.
