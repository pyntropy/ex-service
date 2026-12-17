# Tasks

## 1. Схемы и ошибки

- [x] 1.1 Добавить Pydantic-схему `ProfileRequest` в `schemas.py`: `last_name`/`first_name` (regex буквы/дефисы/пробелы, ≤ 128), `middle_name` (опционально, ≤ 128), `password` (≥ 12, complexity), `password_confirm` — unit-тест на валидацию
- [x] 1.2 Добавить схему ответа `RegistrationProfileResponse` + вложенную `UserProfile` (id, email, phone, last_name, first_name, middle_name, status) — unit-тест
- [x] 1.3 Добавить доменную ошибку `WeakPasswordError` (code="weak_password", 400) в `errors.py`

## 2. Событие и outbox

- [x] 2.1 Создать `src/app/shared/events.py` с `UserRegisteredEvent` (frozen dataclass: user_id, email, device_info, created_at, published_at=None)
- [x] 2.2 Создать миграцию `alembic/versions/0005_outbox.py`: таблица outbox (id UUID v7, event_type, payload JSONB, created_at, published_at NULL) — проверить `alembic upgrade head`
- [x] 2.3 Добавить ORM-модель Outbox в registration (models.py)

## 3. Порты

- [x] 3.1 Расширить `KeycloakAdminPort`: `create_user()`, `set_password()`, `delete_user()` — проверить протокол
- [x] 3.2 Расширить `MockKeycloakAdminAdapter`: create_user возвращает фиксированный UUID, set_password/delete_user — no-op — unit-тест
- [x] 3.3 Расширить `MockKeycloakAdapter` (authz): любой login/password → Ok(MOCK_TOKENS) — unit-тест
- [x] 3.4 Расширить `PreAuthPublicApiProtocol`: `fail_session(pre_auth_id)` + реализация в PreAuthPublicApi — unit-тест

## 4. Use Case complete_registration

- [x] 4.1 Создать `src/app/modules/registration/use_cases/complete_registration.py` с классом `CompleteRegistrationUseCase` — проверить импорт
- [x] 4.2 Реализовать извлечение pre_auth + проверку состояния (step=phone_verified) — unit-тесты: истёкшая сессия → Err(FlowExpired), неверный шаг → Err(InvalidStep)
- [x] 4.3 Реализовать валидацию password == password_confirm — unit-тест: не совпадают → Err(WeakPasswordError)
- [x] 4.4 Реализовать создание пользователя Keycloak (create_user + set_password) — unit-тесты: успех, Keycloak недоступен → Err(ProviderUnavailableError)
- [x] 4.5 Реализовать транзакцию UoW (users + auth_sessions + outbox + add_event) — unit-тест с FakeUoW: успех → Ok
- [x] 4.6 Реализовать компенсацию при сбое БД (delete_user best-effort + fail_session) — unit-тесты: БД упала → Err(InternalError), компенсация упала → fail_session вызван
- [x] 4.7 Реализовать password grant (KeycloakPort.authenticate) + complete_session — unit-тесты: grant упал → Err(ProviderUnavailableError), успех → Ok(RegistrationProfileResponse)

## 5. Router и Public API

- [x] 5.1 Реализовать `POST /api/v1/registration/profile` в `router.py`: приём ProfileRequest, cookie reg_pre_auth, установка cookie refresh_token — integration-тест: успех → 201 + Set-Cookie
- [x] 5.2 Реализовать маппинг ошибок: WeakPassword→400, FlowExpired→403, InvalidStep→409, ProviderUnavailable→503, InternalError→500 — integration-тесты на каждый код
- [x] 5.3 Расширить `RegistrationPublicApiProtocol` и `RegistrationPublicApi` методом `complete_registration` — integration-тест: module_registry.resolve() возвращает инстанс с методом
- [x] 5.4 Зависимости в composition root (main.py): session_factory, KeycloakPort, fail_session — проверить wiring

## 6. Интеграционные тесты

- [x] 6.1 Написать integration-тест полного сценария: POST с валидным профилем → 201 + user + access_token + Set-Cookie refresh_token — `uv run pytest tests/integration/test_registration_profile.py`
- [x] 6.2 Написать integration-тест: слабый пароль → 400 weak_password
- [x] 6.3 Написать integration-тест: истёкшая сессия → 403, неверный шаг → 409
- [x] 6.4 Написать integration-тест: Keycloak недоступен → 503

## 7. Документация и проверка

- [x] 7.1 Обновить `docs/API/registration/profile.md` если логика изменилась в ходе реализации
- [x] 7.2 Запустить полный прогон тестов: `uv run pytest tests/` — все тесты проходят
- [x] 7.3 Запустить линтер и форматтер: `uv run ruff check app tests` и `uv run ruff format app tests` — без ошибок
- [x] 7.4 Запустить типизацию: `uv run pyright app/modules/registration/` — без ошибок типов
- [x] 7.5 Создать Bruno-запрос `ex-bank-api/registration/profile.bru` для ручного тестирования