# Tasks

## 1. Подготовка зависимостей и конфигурации

- [x] 1.1 Добавить зависимости `valkey` (форк redis-py, официальный клиент Valkey) и `cryptography` (Fernet) в `src/pyproject.toml`; проверить `uv sync --group dev` — установка проходит без ошибок
- [x] 1.2 Добавить `PRE_AUTH_ENCRYPTION_KEY` в `src/.env.example` и `docs/admin-guides/startup.md`; проверить, что переменная описана (Fernet-ключ, формат и способ генерации)

## 2. Каркас модуля pre_auth

- [x] 2.1 Создать структуру `src/app/modules/pre_auth/` (ports.py, repository.py, use_cases/, public_api.py, schemas.py, README.md, __init__.py); проверить, что файлы на месте и импорты не падают
- [x] 2.2 Определить `PreAuthPort` (Protocol) в `ports.py`: методы `create`, `get`, `update_fields`, `update_fields_enc`, `complete`, `fail`, `close`; проверить, что Protocol соответствует спецификациям (specs/pre-auth/spec.md)
- [x] 2.3 Определить DTO в `schemas.py`: `PreAuthSession` (type, step, status, ip, user_agent, created_at, email, phone, login_hash, keycloak_sid), `PreAuthSessionData`, входные параметры для каждого метода порта; проверить, что DTO покрывают все поля из specs

## 3. Valkey-адаптер

- [x] 3.1 Реализовать `ValkeyPreAuthAdapter` в `src/app/infrastructure/pre_auth/valkey_adapter.py`: подключение к Valkey через `VALKEY_URL`, методы порта (create/get/update_fields/update_fields_enc/complete/fail/close); проверить unit-тест с FakeValkey (или mock) — все методы работают
- [x] 3.2 Реализовать шифрование ПДн (Fernet) в адаптере: `_encrypt`/`_decrypt`; ключ из `Settings.pre_auth_encryption_key`; проверить unit-тест — зашифрованные данные расшифровываются корректно, в Valkey лежит только шифротекст
- [x] 3.3 Реализовать sliding TTL: `EXPIRE pre_auth:{id} 1800` при каждом действии (create, update_fields, complete); проверить unit-тест — TTL обновляется, истечение по таймауту возвращает `pre_auth_expired`
- [x] 3.4 Реализовать `MockPreAuthAdapter` в `src/app/infrastructure/pre_auth/mock_adapter.py` для тестов; проверить, что mock соответствует поведению боевого адаптера (те же состояния, те же ошибки)

## 4. Use cases

- [x] 4.1 Реализовать `CreatePreAuthSessionUseCase` в `use_cases/create_pre_auth_session.py`: создание сессии (type=registration/login), валидация initial step, генерация UUID v7, запись в Valkey; проверить unit-тест — успех для обоих типов, ошибка при неизвестном type
- [x] 4.2 Реализовать `StepPreAuthSessionUseCase` в `use_cases/step_pre_auth_session.py`: обновление шага с валидацией переходов state-машины (registration: email→email_verified→phone→phone_verified→completed; login: otp_pending→completed), обновление TTL, шифрование ПДн при обновлении email/phone; проверить unit-тест — успех для валидных переходов, ошибка `invalid_step` для невалидных
- [x] 4.3 Реализовать `CompletePreAuthSessionUseCase` в `use_cases/complete_pre_auth_session.py`: пометка сессии как `completed`, расшифровка ПДн для завершения (email/телефон для регистрации, user_id/keycloak_sid для входа); проверить unit-тест — успех, ошибка при истёкшей сессии (`pre_auth_expired`)
- [x] 4.4 Реализовать `GetPreAuthSessionUseCase` в `use_cases/get_pre_auth_session.py`: чтение сессии по `pre_auth_id` (для проверки статуса перед OTP и других операций); проверить unit-тест — успех, ошибка `pre_auth_expired` при истёкшей сессии

## 5. Public API и регистрация

- [x] 5.1 Реализовать `PreAuthPublicApiProtocol` в `public_api.py`: методы-обёртки над use cases (async, возвращают Result[T, DomainError]); проверить, что Protocol соответствует регламенту §6 (архитектура)
- [x] 5.2 Зарегистрировать контракт в `ModuleRegistry`: `module_registry.register_contract(PreAuthPublicApiProtocol, instance)` в `wire_contracts()` (main.py, composition root — модуль не может импортировать infrastructure); проверить, что регистрация проходит при старте
- [x] 5.3 Реализовать `PreAuthPublicApi` (реализация Protocol) в `public_api.py`: делегирование вызовов use cases; проверить unit-тест — все методы работают через FakeUoW/FakeValkey

## 6. Тесты

- [x] 6.1 Написать unit-тесты для `CreatePreAuthSessionUseCase`: успех (registration, login), ошибка при неизвестном type; проверить `uv run pytest tests/unit/modules/pre_auth/` — все тесты проходят
- [x] 6.2 Написать unit-тесты для `StepPreAuthSessionUseCase`: успех для всех валидных переходов (registration: 4 перехода, login: 1 переход), ошибка `invalid_step` для невалидных, ошибка `pre_auth_expired` при истёкшей сессии; проверить — все тесты проходят
- [x] 6.3 Написать unit-тесты для `CompletePreAuthSessionUseCase`: успех (registration, login), ошибка `pre_auth_expired`; проверить — все тесты проходят
- [x] 6.4 Написать unit-тесты для `GetPreAuthSessionUseCase`: успех, ошибка `pre_auth_expired`; проверить — все тесты проходят
- [x] 6.5 Написать unit-тесты для `ValkeyPreAuthAdapter`: подключение, create/get/update/complete/expire, шифрование ПДн, sliding TTL; проверить — все тесты проходят
- [x] 6.6 Написать unit-тесты для `PreAuthPublicApi`: все методы через FakeUoW/FakeValkey; проверить — все тесты проходят

## 7. Документация и границы модуля

- [x] 7.1 Написать `README.md` для модуля `pre_auth`: описание (модуль-механизм, ephemeral-состояние в Valkey), публичные методы (PreAuthPublicApiProtocol), зависимости (Valkey, cryptography), потребители (registration, authz); проверить, что README покрывает требования регламента §14
- [x] 7.2 Добавить forbidden-контракт в `.importlinter`: модуль `pre_auth` не импортируется извне кроме `public_api`; проверить `uv run lint-imports` — контракты проходят

## 8. Интеграционная проверка

- [x] 8.1 Проверить, что модуль импортируется при старте приложения (`uv run uvicorn app.main:app` — без ошибок); проверить, что `discover_modules()` подхватывает `pre_auth` (модель, public_api)
- [x] 8.2 Запустить полный прогон тестов (`uv run pytest`) — все тесты проходят, включая существующие
- [x] 8.3 Запустить линтер и форматтер (`uv run ruff check app tests`, `uv run ruff format app tests`) — без ошибок
- [x] 8.4 Запустить типизацию (`uv run pyright`) — без новых ошибок (существующие 14 в test_config/test_logger/test_keycloak_adapter — до этой ветки, не затрагивают pre_auth)

## Workflow follow-up

- Archive the change after the project's review requirements are satisfied.
- Verify the archived result.