# Tasks

## 1. Схемы и ошибки

- [x] 1.1 Добавить Pydantic-схему `PhoneRequest` в `schemas.py` (поле `phone: str` с валидацией E.164) — unit-тест на валидацию
- [x] 1.2 Добавить схему ответа `RegistrationPhoneResponse` в `schemas.py` (поле `step: str`) — unit-тест
- [x] 1.3 Проверить наличие доменных ошибок в `errors.py`: `FlowExpired`, `InvalidStep`, `RateLimitError`, `ProviderUnavailableError` — все уже есть из предыдущих changes

## 2. Use Case send_phone_otp

- [x] 2.1 Создать `src/app/modules/registration/use_cases/send_phone_otp.py` с классом `SendPhoneOtpUseCase` — проверить импорт и сигнатуру `execute()`
- [x] 2.2 Реализовать извлечение pre_auth из cookie (Router передаёт `pre_auth_id` в Use Case) — unit-тест с FakePreAuthApi
- [x] 2.3 Реализовать проверку состояния pre_auth (`status=active`, `step=email_verified`) — unit-тесты: истёкшая сессия → `Err(FlowExpired)`, неверный шаг → `Err(InvalidStep)`
- [x] 2.4 Реализовать rate-limit вызов (`RateLimitPort.check("phone", hmac_phone)`) с фейковым портом — unit-тест: превышение лимита → `Err(RateLimitError)`
- [x] 2.5 Реализовать проверку занятости телефона (`KeycloakAdminPort.find_user_by_phone`) с фейковым портом — unit-тесты: телефон занят → `Ok` без отправки SMS, телефон свободен → продолжение
- [x] 2.6 Реализовать обновление pre_auth (`PreAuthPublicApiProtocol.step_session`) с фейковым портом — unit-тест: успех → вызов step_session
- [x] 2.7 Реализовать отправку SMS-OTP (`OtpPublicApiProtocol.send_otp`) с фейковым портом — unit-тест: успех → `Ok(RegistrationPhoneResponse(step="phone_otp_sent"))`
- [x] 2.8 Реализовать обработку ошибок портов (ProviderUnavailable) — unit-тест: каждый порт возвращает ошибку → Use Case возвращает `Err(ProviderUnavailableError)`

## 3. Router эндпоинта

- [x] 3.1 Реализовать `POST /api/v1/registration/phone` в `router.py`: приём `PhoneRequest`, извлечение cookie `reg_pre_auth`, вызов Use Case — integration-тест через `TestClient`: успех возвращает `201` с телом
- [x] 3.2 Реализовать маппинг ошибок: `FlowExpired` → `403`, `InvalidStep` → `409`, `RateLimitError` → `429`, `ProviderUnavailableError` → `503` — integration-тесты на каждый код ошибки

## 4. Public API модуля

- [x] 4.1 Расширить `RegistrationPublicApiProtocol` методом `send_phone_otp(input: PhoneRequest, pre_auth_id: str) -> Result[...]` — проверить соответствие сигнатуре Use Case
- [x] 4.2 Зарегистрировать новый метод в `RegistrationPublicApi` (делегирование Use Case) — integration-тест: `module_registry.resolve()` возвращает инстанс с методом

## 5. Интеграционные тесты

- [x] 5.1 Написать integration-тест полного сценария: POST с валидным телефоном → 201 + step='phone_otp_sent' (с mock-адаптерами всех портов) — `uv run pytest tests/integration/test_registration_phone.py`
- [x] 5.2 Написать integration-тест занятого телефона: mock Keycloak возвращает пользователя → 201 без отправки SMS, лог содержит `registration_phone_taken`
- [x] 5.3 Написать integration-тест истёкшей сессии: mock PreAuthApi возвращает PreAuthExpired → 403
- [x] 5.4 Написать integration-тест неверного шага: mock PreAuthApi возвращает сессию с step='email' → 409

## 6. Документация и проверка

- [ ] 6.1 Обновить `docs/API/registration/phone.md` если логика изменилась в ходе реализации (спека уже написана, но могут быть уточнения)
- [x] 6.2 Запустить полный прогон тестов: `uv run pytest tests/` — все тесты проходят
- [x] 6.3 Запустить линтер и форматтер: `uv run ruff check app tests` и `uv run ruff format app tests` — без ошибок
- [x] 6.4 Запустить типизацию: `uv run pyright` — без ошибок типов
- [x] 6.5 Создать Bruno-запрос `ex-bank-api/registration/phone.bru` для ручного тестирования