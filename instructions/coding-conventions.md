# Coding conventions

Правила написания кода для `ex-service` (Ex-bank). Читать перед реализацией любой фичи.
Слоистая архитектура: **controller (router) → service → repository**.

## Структура `src/app/`

Каноническая целевая структура — в [project-structure.md](./project-structure.md):
вертикальные бизнес-модули (`modules/<name>/`), внутри каждого — слои
`api/ → services/ → repositories/` плюс `models/` и `schemas/`.
Сквозные вещи — в `core/`, `common/`, `integrations/`, `messaging/`.

## Слои и границы

- **Controller (modules/<name>/api/)**: приём request, валидация через Pydantic-схемы, вызов service,
  формирование response. Никакой бизнес-логики и работы с БД.
- **Service (modules/<name>/services/)**: бизнес-правила и оркестрация. Не знает про HTTP
  (не возвращает `Response`, не бросает `HTTPException`) и не содержит SQL.
- **Repository (modules/<name>/repositories/)**: только доступ к данным через
  SQLAlchemy ORM-запросы (`select()`, session, unit of work). Raw SQL не пишем;
  бизнес-логики не содержит. Возвращает доменные модели/DTO, не HTTP-сущности.
- Вызовы только «вниз»: api → service → repository. Обратных и «горизонтальных»
  вызовов (api → repository, service → service другого домена) избегать.
- Зависимости внедрять через `Depends`, не импортировать слои напрямую в бизнес-логике.

## FastAPI / HTTP

- Роутеры — `APIRouter` с тегом и явными `response_model` на каждом эндпоинте.
  Все роутеры модулей монтируются под `/api/v1` в `main.py`.
- Валидация входа/выхода — только через Pydantic-схемы из `schemas/`, не dict «на глаз».
- `async def` для handler'ов; БД-доступ — через async SQLAlchemy (`AsyncSession`,
  драйверы aiosqlite/asyncpg); sync-вызовы — только через `run_in_threadpool`.
- Единый формат ошибок: доменные исключения в `core/exceptions.py`,
  конвертация в HTTP — через exception handler'ы в `main.py`.

## База данных

- ORM — **SQLAlchemy 2.0, с самого начала**: модели в `modules/<name>/models/`,
  запросы — только в repositories. Raw SQL не пишем.
- Код должен быть переносим между SQLite и Postgres: generic-типы SQLAlchemy,
  без диалект-специфичных типов/функций и SQL-синтаксиса.
- Миграции — **Alembic**.
- Параметры подключения — только из env (`core/config.py`), без hardcode путей к файлу БД.

TODO: политика транзакций (где открывать/коммитить).

## Комментарии и документация кода

- Проектом руководит системный аналитик / инженер-проектировщик, который читает код,
  чтобы понимать поведение системы. Поэтому docstring к **каждому** методу/функции —
  на русском: что делает, параметры, возвращаемое значение, побочные эффекты.
- Сложные участки бизнес-логики (services) пояснять комментариями на русском.
- Названия сущностей в комментариях сверять с терминологией из `instructions/` — код и спеки
  должны говорить одними словами.

## Прочее

- Имена: файлы/функции/переменные — snake_case, классы — PascalCase, на английском.
- Type hints обязательны на публичных функциях.
- Конфиг — через `pydantic-settings` (env), без чтения `os.environ` в бизнес-коде.

TODO: тесты (pytest + httpx `TestClient`), линтер/форматтер (ruff) — зафиксировать
команды после появления `pyproject.toml`.

# AGENTS.md — Архитектурный регламент bank-edo-backend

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

- main.py сканирует src/modules/* и импортирует models.py, public_api.py,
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

## 13. Тесты

- tests/unit/ — UseCase + FakeUoW + FakePublicApi (без БД, без HTTP)
- tests/integration/ — API через httpx + тестовая БД
- tests/test_architecture.py — import-linter
- Каждый Use Case обязан иметь unit-тест на успех и на каждый Err-сценарий
- Запрещено: unit-тест, который ходит в реальную БД

## 14. Что делать при добавлении нового модуля

1. Создать src/modules/<name>/ с обязательными файлами: router.py,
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