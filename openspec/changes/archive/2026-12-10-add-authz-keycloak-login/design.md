# Design

## Context

См. proposal.md — Why. Текущее состояние кода: только `core/config.py`,
`core/logger.py`, `main.py` (health-check), baseline-миграция. Модулей нет,
`core/result.py`, `core/registry.py`, UoW, event_bus и security отсутствуют —
этот change закладывает Result-паттерн, ModuleRegistry и discover_modules() как
минимальное ядро под первый модуль. Keycloak 26.4 поднят в docker-compose
(хост-порт 18080, `.env.example` уже содержит `KC_*`). Архитектурный
регламент — `.planning/architecture.md` (правила 1–7, 11–13 здесь применяются).

## Goals / Non-Goals

**Goals:**

- Вертикальный срез: `POST /api/v1/authz/login` → Use Case → порт → адаптер →
  Keycloak (password grant) → токены в ответе.
- Задать эталонную структуру модуля и адаптера для всех будущих модулей.
- Bootstrap: `core/result.py`, `core/registry.py`, discover в `main.py`,
  глобальный 500-handler.

**Non-Goals (design-level):**

- Проверка JWT / `get_current_user` (потребуют `core/security.py` — отдельный change).
- Refresh/logout, хранение токенов на стороне сервиса (сервис — stateless-шлюз).
- События аудита входа (нет модуля `audit/`; вернёмся, когда он появится).

## Decisions

### D-1. Структура файлов (где именно живут методы)

Модуль `authz` — bounded context аутентификации; учётки живут в Keycloak,
своих таблиц в БД у модуля нет:

```
src/app/
├── core/
│   ├── result.py                  # Result[T, E]: Ok/Err (bootstrap, новый)
│   └── registry.py                # ModuleRegistry: register_contract/resolve (новый)
├── infrastructure/
│   └── keycloak/                  # имя каталога = имя внешнего сервиса (ср. abs_bank/)
│       ├── keycloak_adapter.py    # боевой адаптер: httpx, password grant
│       └── mock_adapter.py        # mock-адаптер (тесты/локальная разработка)
├── modules/
│   └── authz/
│       ├── router.py              # POST /api/v1/authz/login; Err → HTTP (_map_error)
│       ├── schemas.py             # LoginRequest (login, password), LoginResponse
│       ├── errors.py              # AuthzError-и: InvalidCredentials, ProviderUnavailable (public surface)
│       ├── ports.py               # KeycloakPort (Protocol) + DTO KeycloakTokens
│       ├── public_api.py          # AuthzPublicApiProtocol + AuthzPublicApi + create_authz_public_api(port)
│       ├── use_cases/
│       │   └── login.py           # LoginUseCase(keycloak: KeycloakPort).execute(dto) -> Result
│       └── README.md              # публичные методы и зависимости (правило 14.5)
└── main.py                        # discover_modules()/discover_routers(), wiring адаптеров, 500-handler
```

Тесты: `src/tests/unit/modules/authz/test_login_use_case.py` (fake-порт),
`src/tests/integration/test_authz_login.py` (mock-адаптер, httpx AsyncClient).

Альтернатива «адаптер внутри модуля» отклонена: правила 1 и 7 регламента —
`modules/` не импортирует `infrastructure/`, зависимости входят только через
порт, реализуемый адаптером вне модуля.

В корне репозитория — папка `postman/authz/` с Postman-коллекцией запроса
`POST /api/v1/authz/login` (формат v3 YAML; см. D-11).

### D-2. Порт: `KeycloakPort` в `modules/authz/ports.py`

```python
@dataclass(frozen=True)
class KeycloakTokens:
    access_token: str
    token_type: str
    expires_in: int
    refresh_token: str | None

class KeycloakPort(Protocol):
    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]: ...
```

Порт возвращает `Result`, а не raise: ожидаемые ошибки (неверные учётные данные,
недоступность IdP) — это Err согласно правилу 5. Альтернатива «порт бросает
исключение, Use Case ловит» отклонена — Result единый для всего стека.

### D-3. Адаптеры в `infrastructure/keycloak/`, выбор через config

- `KeycloakAdapter`: `POST {KC_URL}/realms/{KC_REALM}/protocol/openid-connect/token`,
  form-encoded: `grant_type=password`, `client_id`, `username`, `password`,
  `client_secret` (если задан). Таймаут (дефолт 5с).
  - HTTP 200 → `Ok(KeycloakTokens)`.
  - HTTP 400/401 с `invalid_grant` → `Err(InvalidCredentials)`.
  - Сетевая ошибка/таймаут/5xx → `Err(ProviderUnavailable)`.
- `MockAdapter`: фиксированный валидный профиль учёток (env или константа),
  остальное — `Err(InvalidCredentials)`; недоступность не моделируется.
- Выбор: `Settings.auth_provider: Literal["keycloak", "mock"]`, дефолт
  `"keycloak"`; `if` по типу адаптера в бизнес-коде запрещён (правило 7),
  развилка только в composition root (`main.py`).

Альтернатива «детектить Keycloak по наличию KC_URL» отклонена — явный выбор
через env предсказуемее и соответствует правилу 7.

### D-4. DI: composition root в `main.py`, резолв через ModuleRegistry

Модуль не может импортировать `infrastructure/`, поэтому регистрация контракта
с инжектом порта выполняется не «в конце public_api.py» (как в типичном случае
правила 6), а в composition root:

1. `main.py` строит адаптер по `settings.auth_provider`.
2. Вызывает `create_authz_public_api(port)` из `modules/authz/public_api.py`
   (фабрика — публичная точка модуля).
3. `module_registry.register_contract(AuthzPublicApiProtocol, api)`.
4. `router.py` в эндпоинте делает `module_registry.resolve(AuthzPublicApiProtocol)`.

`discover_modules()` сканирует `app/modules/*`: импортирует `public_api.py`,
`event_handlers.py` (если есть) и подключает `router.py` каждого модуля
(правило 11). Регистрация конкретных контрактов с зависимостями — явный шаг
wiring в `main.py` (для первого модуля это одна строка; шаблон тиражируется).

Альтернативы отклонены: `app.state` + провайдеры (магический глобальный
стейт), конструктор роутера с зависимостями (требует ручного wiring каждого
роутера и ломает discover).

### D-5. `core/result.py` — минимальный Result

Классы `Ok(value)` / `Err(error)` с полями `is_ok/is_err`, доступом к
`value`/`error`, без map/and_then «на всякий случай» (правило об
овер-инжиниринге). Альтернатива — библиотека (`result`, `returns`) отклонена:
~40 строк своего кода меньше зависимостей и проще тестировать.

### D-6. У модуля нет `models.py`/`repository.py`

Правило 14 требует их для нового модуля, но у `authz` нет доменных сущностей и
таблиц (учётки — в Keycloak). Пустые файлы = «код на всякий случай» (запрет
AGENTS.md). Отклонение зафиксировано здесь и в README модуля; при появлении
локальных сущностей (сессии, MFA-настройки) файлы добавляются по правилу 14.

### D-7. Login — read-only сценарий: без UoW и событий

Записей в БД нет → UoW не используется (правило 4 применимо к операциям
записи). События входа не публикуем: модуль `audit/` не существует, а публиковать
событие вне `shared/events.py` запрещено (правило 9). Возврат к аудиту входа —
отдельный change при появлении `audit/`.

### D-8. Конфигурация (`core/config.py`, `.env.example`)

Новые поля `Settings` (дефолты совпадают с docker-compose):

| По переменной | Поле | Дефолт |
|---|---|---|
| `AUTH_PROVIDER` | `auth_provider: Literal["keycloak", "mock"]` | `keycloak` |
| `KC_URL` | `kc_url: str` | `http://localhost:18080` |
| `KC_REALM` | `kc_realm: str` | `ex-bank` |
| `KC_CLIENT_ID` | `kc_client_id: str` | `ex-service` |
| `KC_CLIENT_SECRET` | `kc_client_secret: SecretStr \| None` | `None` |

`.env.example`: раскомментировать `KC_URL`/`KC_REALM`, добавить
`KC_CLIENT_ID`, `KC_CLIENT_SECRET`, `AUTH_PROVIDER`. Эксплуатационное
предусловие боевого режима: в realm `ex-bank` создан confidential-клиент с
включённым Direct Access Grants (настраивается в админке Keycloak, не кодом).

### D-9. Ошибки и HTTP-слой

- `router.py` — единственное место маппинга Err → HTTP (правило 5):
  `InvalidCredentials` → 401 `invalid_credentials`; `ProviderUnavailable` →
  503 `provider_unavailable`. Тело — `{"error": {"code", "message"}}`.
- Валидация тела — pydantic-модель `LoginRequest` (`login`, `password` —
  обязательные, непустые): 422 отдаёт сам FastAPI до входа в Use Case.
- Глобальный `@app.exception_handler(Exception)` в `main.py`: 500 с тем же
  форматом тела, без деталей исключения; логирование — через structlog.

### D-10. Зависимости

`httpx` переносится из dev-группы в основные (`pyproject.toml`) — боевой
адаптер использует его в рантайме. Иных новых зависимостей нет (JWT не
валидируем — только транслируем токен).

### D-11. Postman-коллекция в `postman/authz/`

В корне репозитория создаётся коллекция Postman **v3.0.0** (формат Postman v12,
март 2026: git-native, YAML вместо JSON) — каталог `postman/authz/login/`:

- `.resources/definition.yaml` — метаданные коллекции и переменная `BASE_URL`
  (дефолт `http://localhost:8000`);
- `login.request.yaml` — `POST {{BASE_URL}}/api/v1/authz/login`, заголовок
  `Content-Type: application/json`, тело `{"login": ..., "password": ...}`;
- `.resources/login.resources/examples/*.example.yaml` — сохранённые примеры
  ответов 200/401/422/503.

Корневой `.postman/resources.yaml` регистрирует коллекцию через `localResources`
(авто-скан CLI ожидает `postman/collections/`, наш путь — прямое указание
пользователя). Проверка: `postman collection lint postman/authz/login` и
`postman collection run postman/authz/login` против запущенного сервиса (200).

Папка в корне — прямое указание пользователя; единственный артефакт вне `src/`
и `.planning/` (исключение зафиксировано здесь). Коллекция поддерживается
вручную при изменении контракта эндпоинта, автогенерации нет. Формат v2.1.0
(один JSON-файл) отвергнут: Local Mode Postman v12 не поддерживает JSON-коллекции.

## Risks / Trade-offs

- [Password grant устаревает в OAuth2-мире] → принят по требованию (login+password
  → токен); Keycloak 26.x его поддерживает; миграция на authorization code flow —
  отдельный change, когда появится фронтенд-редирект.
- [Клиент Keycloak не за provisioned → боевой вход не работает] → тесты идут
  через mock-адаптер и не зависят от Keycloak; provisioning описан как
  эксплуатационный шаг в tasks (manual-проверка локально).
- [Первый модуль задаёт шаблон — ошибка структуры масштабируется] → структура
  повторяет целевой план из architecture.md дословно; отклонения (D-6)
  задокументированы.
- [Утечка пароля/токена в логи] → пароль нигде не логируется, токены не
  логируются; маскирующий логгер уже есть; unit-тест на отсутствие пароля
  в log-записях.

## Migration Plan

Изменение аддитивное: новых таблиц и миграций нет. Развёртывание: обновить
env (`AUTH_PROVIDER`, `KC_*`), задеплоить, smoke-проверить `POST
/api/v1/authz/login` против реального Keycloak (curl). Откат — revert
коммита; состояние БД не затрагивается.

## Open Questions

- Имя клиента в Keycloak (`ex-service` vs `account`): дефолт `ex-service`,
  переопределяется `KC_CLIENT_ID` — уточняется при provisioning инстанса,
  на код и задачи не влияет.
