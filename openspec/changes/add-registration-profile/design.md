# Design

## Context

Финальный шаг регистрации — самый сложный: он затрагивает Keycloak (admin API + password grant), БД (users, auth_sessions, outbox — транзакция UoW) и pre_auth (завершение сессии). Модуль `registration` уже имеет 4 метода; `identity` предоставляет репозитории User/AuthSession; `authz` — KeycloakPort (password grant); UoW поддерживает события (add_event → публикация после commit).

## Goals / Non-Goals

**Goals:**
- Реализовать пятый шаг регистрации по спеке `docs/API/registration/profile.md`
- Транзакция БД: users + auth_sessions + outbox атомарно; событие только после commit
- Компенсация при сбое БД: delete_user best-effort, fail_session при провале
- Валидация ФИО/пароля: Pydantic (формат) + Use Case (weak_password — совпадение паролей)

**Non-Goals:**
- Боевой KeycloakAdminAdapter (mock — для MVP, отдельный change при деплое)
- Outbox-воркер Celery (публикация outbox — отдельный change)
- Frontend (отдельный Vue-проект)

## Decisions

### 1. Валидация ФИО и пароля

**Решение:** Pydantic-валидация в `ProfileRequest` (regex для ФИО, min_length для пароля). Use Case дополнительно проверяет `password == password_confirm` → `Err(WeakPasswordError)` → 400.

**Обоснование:** формат проверяется до входа в Use Case (422), а совпадение паролей — бизнес-правило с собственной семантикой ошибки (400 weak_password, отдельный код в спеке).

**Альтернативы:** вся валидация в Use Case — не даёт 422 на формат; вся в Pydantic — не различает 400/422.

### 2. Создание пользователя в Keycloak

**Решение:** `KeycloakAdminPort.create_user()` + `set_password()` — расширение порта модуля registration. Mock-адаптер возвращает фиксированный UUID.

**Обоснование:** порт уже существует в модуле registration (find_user_by_email/phone); расширение не нарушает границы.

### 3. Транзакция UoW: users + auth_sessions + outbox

**Решение:** Use Case открывает `async with uow:` (инжект session_factory через конструктор), вызывает `UserRepository.create()` и `AuthSessionRepository.create()` (репозитории identity — импорт извне модуля registration допустим: репозитории — публичный read-only surface по правилам архитектуры; alternatively — свой repository в registration, но это дублирование). Событие `UserRegisteredEvent` добавляется через `uow.add_event()` — публикация после commit.

**Проблема:** репозитории identity — приватные файлы модуля (правило 2: repository.py — private). Импорт из registration нарушил бы границы.

**Решение (принято):** в модуле registration создаётся собственный `repository.py` с записью в таблицы users/auth_sessions/outbox (модели identity импортируются как read-only public surface — models.py публичны). Outbox-таблица — новая миграция 0005.

### 4. Password grant

**Решение:** Use Case вызывает `KeycloakPort.authenticate(email, password)` (порт authz, инжектится в конструктор). Mock-адаптер принимает любой email + пароль из запроса (расширение mock: любой login/password → Ok(MOCK_TOKENS)).

**Обоснование:** KeycloakPort уже существует в authz; расширение mock-адаптера — минимальное изменение.

### 5. Компенсация при сбое БД

**Решение:** Use Case ловит исключение при `uow.commit()` → вызывает `KeycloakAdminPort.delete_user()` (best-effort) → при успехе возвращает Err(InternalError); при провале компенсации — `PreAuthPublicApiProtocol.fail_session()` (метод расширяется) + лог.

**Проблема:** в pre_auth нет fail_session.

**Решение (принято):** расширить PreAuthPublicApiProtocol методом `fail_session(pre_auth_id)` — state-машина: completed/failed терминальны, переход active → failed допустим.

### 6. Cookie refresh_token

**Решение:** Router устанавливает `Set-Cookie: refresh_token=<jwt>; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/authz` (по спеке).

## Risks / Trade-offs

**[Риск] Keycloak создаёт пользователя, БД падает** → **Митигация:** компенсация delete_user (best-effort) + fail_session + лог для ИБ-алерта.

**[Trade-off] Свой repository в registration вместо репозиториев identity** → **Принято:** соблюдение границ модулей (репозитории приватны); модели identity импортируются как public surface (read-only).

**[Риск] Mock-адаптеры не покрывают боевое поведение** → **Митигация:** боевой KeycloakAdminAdapter — отдельный change при деплое; mock возвращает фиксированные UUID — достаточен для MVP-тестов.

**[Риск] Outbox-воркер не реализован** → **Принято:** событие пишется в outbox (атомарно с данными), публикация — заботa отдельного change; при отсутствии воркера события накапливаются (at-least-once после запуска воркера).