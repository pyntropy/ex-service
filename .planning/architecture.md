# Архитектура и структура ex-service

**Обновлено:** 2026-12-10

Этот документ объединяет архитектурный регламент (правила слоёв, UoW, Result, границы модулей) и целевую структуру проекта. Единственный источник правды по архитектуре и организации кода.

---

## Часть 1: Целевая структура проекта

# ex-service/
├── AGENTS.md                       # Главный документ агента
├── docker-compose.yml              # Локальная инфраструктура (Postgres, Keycloak, Valkey)
├── opencode.json                   # Конфиг OpenCode (инструкции агента)
├── .planning/                      # Артефакты GSD
│   ├── architecture.md             # Этот файл: регламент + целевая структура
│   ├── project-description.md      # Описание проекта: домен, сущности, scope
│   └── codebase/                   # Карта реального состояния кода (GSD map)
└── src/                            # Корень Python-проекта (uv)
    ├── .env.example                # Пример переменных окружения
    ├── pyproject.toml              # Зависимости, линтер, тесты
    ├── uv.lock                     # Lock-файл uv
    ├── app/                        # Импортируемый пакет приложения
    │   ├── main.py                 # Точка входа FastAPI, discover_modules()
    │   ├── core/                   # Ядро фреймворка (config, database, UoW, etc.)
    │   │   ├── config.py           # Настройки через pydantic-settings
    │   │   ├── database.py         # AsyncSession, connection pool
    │   │   ├── uow.py              # Unit of Work (ACID + события)
    │   │   ├── event_bus.py        # Публикация событий после commit
    │   │   ├── ports.py            # Общие порты (FileStoragePort, etc.)
    │   │   ├── logger.py           # structlog + маскирование ПДн
    │   │   ├── middleware/         # ASGI middleware (request-id, rate-limit и др.)
    │   │   │   ├── request_id.py   # RequestIdMiddleware (request-id трассировка)
    │   │   │   └── __init__.py     # Публичный API пакета (реэкспорт классов)
    │   │   ├── security.py         # JWT, Depends(get_current_user)
    │   │   ├── exceptions.py       # RFC 7807 для HTTP-слоя
    │   │   ├── result.py           # Result[T, DomainError] + хелперы
    │   │   └── registry.py         # ModuleRegistry (register_contract/resolve)
    │   ├── infrastructure/         # Адаптеры (реализация портов)
    │   │   ├── storage/            # S3/MinIO, local
    │   │   ├── brokers/            # Kafka, memory
    │   │   ├── crypto/             # КриптоПро, mock
    │   │   ├── keycloak/           # Keycloak IdP (боевой + mock) — authz
    │   │   └── abs_bank/           # АБС (боевой + mock)
    │   ├── shared/                 # Единственная точка пересечения модулей
    │   │   ├── events.py           # Контракты событий
    │   │   └── dto.py              # Контракты синхронных вызовов
    │   └── modules/                # Изолированные bounded contexts
    │       ├── authz/              # Аутентификация: логин/пароль → токены Keycloak
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── errors.py
    │       │   ├── ports.py        # KeycloakPort
    │       │   ├── public_api.py   # + AuthzPublicApiProtocol
    │       │   ├── use_cases/      # 1 файл = 1 действие
    │       │   │   └── login.py
    │       │   └── README.md       # без models/repository: учётки в Keycloak (D-6)
    │       ├── identity/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py   # private
    │       │   ├── public_api.py   # + *PublicApiProtocol
    │       │   ├── event_handlers.py  # private
    │       │   ├── use_cases/      # 1 файл = 1 действие
    │       │   │   └── verify_authority.py
    │       │   └── README.md
    │       ├── kyc/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── validator.py    # JSON Schema engine
    │       │   ├── public_api.py
    │       │   ├── event_handlers.py
    │       │   ├── use_cases/{save_draft.py, submit_kyc.py}
    │       │   └── README.md
    │       ├── documents/
    │       │   ├── router.py
    │       │   ├── consumers.py    # входящие статусы из АБС
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── ports.py        # SignatureVerifierPort
    │       │   ├── public_api.py
    │       │   ├── event_handlers.py
    │       │   ├── use_cases/{upload_document.py, sign_document.py}
    │       │   ├── queries/list_documents.py  # CQRS-lite (read-only)
    │       │   └── README.md
    │       ├── communications/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── event_handlers.py
    │       │   ├── use_cases/send_message.py
    │       │   └── README.md
    │       ├── tasks/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── event_handlers.py
    │       │   ├── queries/get_calendar_events.py
    │       │   └── README.md
    │       ├── accounts/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── ports.py        # AbsAccountPort
    │       │   ├── public_api.py
    │       │   ├── use_cases/create_payment_order.py
    │       │   └── README.md
    │       ├── credits/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── public_api.py
    │       │   ├── use_cases/request_covenant_docs.py
    │       │   └── README.md
    │       ├── trade_finance/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── public_api.py
    │       │   ├── use_cases/apply_for_guarantee.py
    │       │   └── README.md
    │       └── audit/
    │           ├── router.py
    │           ├── models.py       # audit_logs (append-only)
    │           ├── repository.py
    │           ├── event_handlers.py  # слушает все критичные события
    │           └── README.md
    ├── alembic/                    # Миграции PostgreSQL
    │   ├── env.py
    │   ├── versions/
    │   └── alembic.ini
    └── tests/                      # Тесты
        ├── unit/                   # UseCase + FakeUoW + FakePublicApi
        ├── integration/            # API через httpx + тестовая БД
        └── test_architecture.py    # import-linter как тест

---

## Часть 2: Архитектурный регламент

# Архитектурный регламент ex-service

Этот файл — единственный источник правды по архитектуре. Любое изменение
структуры, импортов или бизнес-логики должно соответствовать правилам ниже.
Нарушение правил = блокирующий комментарий на ревью.

## 1. Слоистость (направление зависимостей — только вниз)

api (router) → modules/* (use_cases, public_api) → core / infrastructure → shared

Запрещено:
- core/ импортирует из modules/ или infrastructure/
- shared/ импортирует из modules/, core/, infrastructure/
- modules/*/repository.py или use_cases/ импортируют из другого модуля
  напрямую (только через public_api чужого модуля)
- infrastructure/ импортирует из modules/ (адаптеры знают только порты)

Разрешено:
- modules/*/public_api.py импортирует свои use_cases/ и shared/dto.py
- modules/*/event_handlers.py импортирует shared/events.py
- router.py импортирует свой public_api.py и свой use_cases/

## 2. Границы модуля (public/private surface)

Публично (можно импортировать извне модуля):
- public_api.py — единственная точка входа; каждый метод async,
  возвращает Result[T, DomainError], не бросает исключений для ожидаемых
  ошибок
- schemas.py — Pydantic DTO
- errors.py (если есть) — типы доменных ошибок
- models.py — ORM-типы, но read-only: снаружи можно читать поля,
  нельзя строить select() по чужой таблице

Приватно (импорт извне модуля запрещён import-linter'ом):
- repository.py
- use_cases/
- event_handlers.py
- queries/
- ports.py

## 3. Use Case — один файл = одно действие

- Файл: modules/<module>/use_cases/<verb>_<noun>.py
- Класс: <Verb><Noun>UseCase с единственным публичным методом execute()
- execute() принимает DTO (из schemas.py или shared/dto.py) и возвращает
  Result[T, DomainError]
- Use Case НЕ знает про HTTP, Request, Response, статус-коды
- Use Case получает зависимости (UoW, порты, PublicApiProtocol других
  модулей) через конструктор — никаких глобальных синглтонов
- Вся бизнес-логика сценария — внутри execute(); repository.py только
  выполняет запросы

## 4. Unit of Work и события

- Любая операция записи выполняется внутри `async with uow:`
- uow.commit() вызывается ровно один раз в конце успешного сценария
- Доменные события накапливаются в uow и публикуются в event_bus
  СТРОГО после uow.commit() (transactional outbox)
- Если execute() вернул Err — uow.rollback(), события НЕ публикуются
- Запрещено: публиковать события до commit(), делать commit() внутри
  repository.py, открывать вложенные UoW

## 5. Result-паттерн

- Ожидаемые ошибки (не найдено, нет прав, лимит) — это Err(...),
  а не raise
- Только непредвиденные ошибки (упала БД, баг) — raise, их ловит
  глобальный exception_handler → 500 без утечки внутренностей
- router.py — единственное место, где Err превращается в HTTPException
  (через _map_*_error)
- Формат ошибки наружу — RFC 7807: {"error": {"code": ..., "message": ...}}

## 6. Protocol-контракты и ModuleRegistry

- Каждый public_api.py определяет <Module>PublicApiProtocol (typing.Protocol)
- Потребители (другие модули, фасады, use_cases) зависят от протокола,
  а не от конкретного класса
- Регистрация: в конце public_api.py —
  module_registry.register_contract(<Module>PublicApiProtocol, instance)
- Получение: module_registry.resolve(<Module>PublicApiProtocol)
  (никогда не возвращает None; отсутствие регистрации = падение на старте)
- Запрещено: импортировать конкретный <Module>PublicApi класс из другого
  модуля

## 7. Порты и адаптеры

- Порты: core/ports.py (общие) и modules/<module>/ports.py (специфичные)
- Адаптеры: infrastructure/<area>/<name>_adapter.py
- Боевой и mock-адаптер обязательны для каждой внешней системы
  (S3/MinIO, Kafka, КриптоПро, АБС)
- Выбор адаптера — через config.py (env), не через if в бизнес-коде
- modules/ не импортирует infrastructure/ напрямую — только через порт,
  который инжектится в Use Case

## 8. CQRS-lite: queries/

- queries/ — только чтение, без изменения состояния, без UoW
- Возвращают DTO из schemas.py
- Не содержат бизнес-правил; только выборки и маппинг
- Если для чтения нужна бизнес-логика — это уже Use Case, не query

## 9. События (shared/events.py)

- Контракты событий — только в shared/events.py, immutable (frozen dataclass)
- Имена: <Entity><PastTenseVerb>Event (DocumentSignedEvent)
- event_handlers.py модуля подписывается только на события из shared/events.py
- Запрещено: модуль публикует событие, которое не описано в shared/events.py
- Запрещено: event_handlers.py импортирует другой event_handlers.py

## 10. Автоматическое принуждение границ

- .importlinter содержит контракты: layers, forbidden (по модулям),
  no-cross-module-model-queries, independence (event_handlers)
- tests/test_architecture.py запускает lint-imports как обычный тест
- CI падает при нарушении границ
- Добавление модуля = добавить forbidden-контракт + запись в README +
  регистрацию в discover_modules() (авто, если файлы на месте)

## 11. discover_modules() и discover_routers()

- main.py сканирует src/app/modules/* и импортирует models.py, public_api.py,
  event_handlers.py (если есть) — регистрация контрактов и подписчиков
- router.py модуля подхватывается автоматически, если лежит в
  modules/<name>/router.py
- Добавление модуля НЕ требует правки main.py

## 12. Безопасность и аудит

- Все критичные операции (подпись, смена статуса KYC, платёжка) обязаны
  порождать событие, которое слушает audit/
- audit_logs — append-only; запрещены UPDATE/DELETE на этой таблице
- logger.py маскирует ПДн (ФИО, паспорт, счета) — правило для всех логов
- JWT-проверка — только в core/security.py; модули получают текущего
  пользователя через Depends

## 12a. Middleware

- Все ASGI-middleware живут в каталоге `src/app/core/middleware/`,
  по одному классу на файл (`request_id.py`, `rate_limit.py` и т.п.)
- pure-ASGI (не `BaseHTTPMiddleware`): класс с `__init__(app)` и
  `async __call__(scope, receive, send)`
- Регистрация — `app.add_middleware(...)` в `main.py` сразу после создания
  `app`; порядок: последний добавленный — самый внешний
- Публичный API пакета — `__init__.py` с реэкспортом классов:
  `from app.core.middleware import RequestIdMiddleware`
- Middleware не содержит бизнес-логики; ошибки возвращаются в Err-формате
  API (RFC 7807), не `raise` (правило 5)

## 13. Тесты

- tests/unit/ — UseCase + FakeUoW + FakePublicApi (без БД, без HTTP)
- tests/integration/ — API через httpx + тестовая БД
- tests/test_architecture.py — import-linter
- Каждый Use Case обязан иметь unit-тест на успех и на каждый Err-сценарий
- Запрещено: unit-тест, который ходит в реальную БД

## 14. Что делать при добавлении нового модуля

1. Создать src/app/modules/<name>/ с обязательными файлами: router.py,
   schemas.py, models.py, repository.py, public_api.py, README.md
2. public_api.py: определить Protocol, реализовать, зарегистрировать
   в module_registry
3. Добавить forbidden-контракт в .importlinter
4. Добавить имя модуля в source_modules других forbidden-контрактов
5. README.md: перечислить публичные методы и зависимости
6. Если модуль слушает события — event_handlers.py + подписка в shared/events.py

## 15. Запрещённые паттерны (анти-паттерны)

- ❌ Бизнес-логика в router.py или repository.py
- ❌ Импорт чужого repository.py / use_cases/ / models.py для записи
- ❌ Публикация события до uow.commit()
- ❌ raise для ожидаемых доменных ошибок
- ❌ Глобальные синглтоны вместо DI через конструктор
- ❌ if/else по типу адаптера в бизнес-коде (только через порт)
- ❌ UPDATE/DELETE в audit_logs
- ❌ Логирование ПДн без маскирования
