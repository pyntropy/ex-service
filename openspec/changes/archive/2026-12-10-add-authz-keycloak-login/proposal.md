# Proposal

## Why

В сервисе нет никакой аутентификации: Keycloak уже развёрнут в docker-compose как IdP
(порт 18080, realm готовится в `.env.example`), но код сервиса не умеет ни проверять
логин/пароль, ни выдавать токен. Это первый вертикальный срез (Tracer Bullet):
минимальный путь «HTTP-запрос → модуль → порт → адаптер → внешний IdP», который
проверяет инфраструктуру и задаёт шаблон для всех последующих модулей.

## What Changes

- Новый модуль `authz` (`src/app/modules/authz/`): эндпоинт `POST /api/v1/authz/login` —
  проверка логина/пароля через Keycloak (OpenID Connect password grant) и выдача токена.
- Порт `KeycloakPort` — внутри модуля (`src/app/modules/authz/ports.py`); модуль не знает
  об адаптерах, получает зависимость через конструктор.
- Адаптеры — отдельно, в `src/app/infrastructure/keycloak/` (имя каталога — имя
  внешнего сервиса): боевой `keycloak_adapter.py` (httpx, password grant) и
  `mock_adapter.py`; выбор адаптера — через env (`AUTH_PROVIDER`).
- Bootstrap ядра, которого ещё нет: `core/result.py` (Result-паттерн Ok/Err),
  `core/registry.py` (ModuleRegistry), `discover_modules()` / `discover_routers()` в
  `main.py`, глобальный exception handler (непредвиденные ошибки → 500 без утечек).
- Конфиг: `AUTH_PROVIDER`, `KC_URL`, `KC_REALM`, `KC_CLIENT_ID`, `KC_CLIENT_SECRET`
  в `core/config.py`; обновление `src/.env.example`.
- Зависимость `httpx` — из dev-группы в основные (`pyproject.toml`).
- Тесты: unit на Use Case (fake-порт), integration на эндпоинт (mock-адаптер, без
  внешнего Keycloak).
- Postman-коллекция `postman/authz/login/` в корне репозитория (формат v3 YAML,
  Postman v12) — готовый запрос `POST /api/v1/authz/login` (тело, заголовки,
  `BASE_URL`, примеры ответов).

### Out of scope

- Валидация/проверка JWT и `Depends(get_current_user)` (`core/security.py`) — отдельный change.
- Эндпоинты refresh token, logout, отзыв токенов.
- Аудит-события логина (модуль `audit/` ещё не существует; события опишем, когда появится).
- Контракты import-linter и `tests/test_architecture.py` (пока нет CI и второго модуля).
- Перепроверка realm/client в Keycloak (эксплуатационная настройка инстанса, не код сервиса).
- Фронтенд (отдельный проект).

## Capabilities

### New Capabilities

- `authz/login`: аутентификация пользователя — проверка логина/пароля через внешний IdP
  (Keycloak) и выдача access/refresh токенов; поведение эндпоинта `/api/v1/authz/login`,
  обработка неверных учёток и недоступности IdP.

### Modified Capabilities

(нет — существующие specs `database/migrations` и `observability/logging` не затрагиваются)

## Impact

- Новый код: `src/app/modules/authz/` (6 файлов + README), `src/app/infrastructure/keycloak/`
  (2 адаптера), `src/app/core/result.py`, `src/app/core/registry.py`, `postman/authz/`.
- Изменения: `src/app/main.py` (discover_modules/discover_routers, wiring адаптеров,
  exception handler), `src/app/core/config.py` (новые настройки), `src/pyproject.toml`
  (httpx), `src/.env.example`, `.planning/architecture.md` (`keycloak/` в целевой
  структуре `infrastructure/`).
- Внешняя система: Keycloak (token endpoint realm `ex-bank`); для боевого адаптера нужен
  клиент с включённым Direct Access Grants — эксплуатационное предусловие, не блокирует
  тесты (те идут через mock-адаптер).
- БД не затрагивается: у модуля `authz` нет своих таблиц (учётки живут в Keycloak).
