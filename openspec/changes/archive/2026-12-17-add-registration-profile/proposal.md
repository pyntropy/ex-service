# Proposal

## Why

Пятый и финальный шаг регистрации — создание пользователя: валидация ФИО/пароля, создание пользователя в Keycloak (admin API), единственная запись в БД (users + auth_sessions + outbox) в транзакции UoW, выдача токенов (password grant) и cookie `refresh_token`. Без этого шага регистрация не завершается.

## What Changes

- Схемы `ProfileRequest` (валидация ФИО/пароля на уровне Pydantic) и `RegistrationProfileResponse` (user + access_token + expires_in)
- Доменная ошибка `WeakPasswordError` (400 weak_password)
- Событие `UserRegisteredEvent` в `shared/events.py` (frozen dataclass) + таблица `outbox` (миграция 0005) для transactional outbox
- Use Case `CompleteRegistrationUseCase`: pre_auth → состояние (step=phone_verified) → валидация ФИО/пароля → создание пользователя Keycloak → транзакция UoW (users + auth_sessions + outbox) → complete_session → password grant → компенсация при сбое БД (delete_user best-effort, fail_session)
- Расширение `KeycloakAdminPort`: `create_user()`, `set_password()`, `delete_user()` (+ mock-адаптер)
- `UserRepository.create()`, `AuthSessionRepository.create()` — готовые репозитории модуля identity
- Router: `POST /api/v1/registration/profile` + установка cookie `refresh_token`
- Bruno-запрос `ex-bank-api/registration/profile.bru`

## Capabilities

### New Capabilities

- `registration/profile`: Завершение регистрации — профиль и пароль. Покрывает валидацию ФИО/пароля, создание пользователя в Keycloak, транзакцию БД (users + auth_sessions + outbox), выдачу токенов, компенсацию при сбое.

### Modified Capabilities

- `registration`: расширение `KeycloakAdminPort` (create_user/set_password/delete_user) и `RegistrationPublicApiProtocol` (метод complete_registration)

## Impact

- **Код:** модуль `registration` (use_case, router, schemas, errors, ports, public_api), `identity` (использование репозиториев), `shared/events.py` (новое), `core/uow.py` (outbox-таблица), `infrastructure/keycloak/` (mock-адаптер)
- **БД:** миграция 0005 (таблица outbox)
- **API:** новый эндпоинт `POST /api/v1/registration/profile`
- **Зависимости:** `pre_auth` (get_session, complete_session), `authz` (KeycloakPort.authenticate — password grant), `identity` (репозитории)
- **Документация:** спека `docs/API/registration/profile.md` уже написана
- **Out-of-scope:** боевой KeycloakAdminAdapter, outbox-воркер (Celery), frontend