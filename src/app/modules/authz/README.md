# Модуль authz

Bounded context аутентификации: вход по логину/паролю через внешний IdP (Keycloak).
Учётки живут в Keycloak — своих таблиц в БД у модуля нет.

## Публичная поверхность (можно импортировать извне модуля)

- `public_api.py` — `AuthzPublicApiProtocol`, метод
  `login(request: LoginRequest) -> Result[LoginResponse, AuthzError]`.
  Контракт регистрируется в `ModuleRegistry` через фабрику в composition root
  (`main.py::wire_contracts`): модуль не импортирует `infrastructure/` (D-4).
- `schemas.py` — DTO `LoginRequest` (логин, пароль), `LoginResponse`
  (access_token, token_type, expires_in, refresh_token).
- `errors.py` — доменные ошибки: `InvalidCredentials` → 401,
  `ProviderUnavailable` → 503.

## HTTP

- `POST /api/v1/authz/login` (`router.py`) — вход; Err маппится в
  `{"error": {"code", "message"}}` (единственное место маппинга, правило 5).
  Валидация тела (пустые поля → 422) — на уровне pydantic/FastAPI.

## Зависимости

- Порт `KeycloakPort` (`ports.py`) — реализации во внешнем мире:
  `infrastructure/keycloak/keycloak_adapter.py` (боевой, password grant) и
  `infrastructure/keycloak/mock_adapter.py` (mock); выбор — env `AUTH_PROVIDER`
  (развилка только в composition root, правило 7).
- Ядро: `core/result.py` (Result-паттерн), `core/registry.py` (ModuleRegistry).

## Примечания

- Нет `models.py`/`repository.py`: у модуля нет сущностей и таблиц — отклонение
  от правила 14 зафиксировано в design-решении D-6 изменения
  `add-authz-keycloak-login`. При появлении локальных сущностей файлы добавляются.
- Вход — read-only сценарий: без UoW и событий (D-7). Аудит входа — отдельный
  change при появлении модуля `audit/`.
- Пароль и токены не логируются (правило 12); покрыто unit-тестом
  `tests/unit/modules/authz/test_login_use_case.py`.

## Smoke-проверка против Keycloak (2026-12-10)

Проверено локально (docker compose: Keycloak 26.4, realm `ex-bank`,
confidential-клиент `ex-service` с Direct Access Grants, пользователь `smoke-user`):

- валидные учётные данные → `200`: `token_type=Bearer`, `expires_in=300`,
  JWT содержит `azp=ex-service`, `iss` — realm `ex-bank`;
- неверный пароль → `401 {"error": {"code": "invalid_credentials", ...}}`;
- в логах сервиса отсутствуют пароль и значения токенов (проверено grep).

Эксплуатационная заметка: в Keycloak 26.4 смена пароля пользователя через admin API —
PUT `/admin/realms/{realm}/users/{id}/reset-password` (POST отдаёт 404);
альтернатива — передать `credentials` сразу при создании пользователя.
