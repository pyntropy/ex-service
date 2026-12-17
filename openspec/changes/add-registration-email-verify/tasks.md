# Tasks

## 1. Схемы и ошибки

- [x] 1.1 Добавить Pydantic-схему `OtpCodeRequest` в `schemas.py` (поле `code: str` с валидацией 6 цифр) — unit-тест на валидацию
- [x] 1.2 Добавить схему ответа `RegistrationEmailVerifyResponse` в `schemas.py` (поле `step: str`) — unit-тест
- [x] 1.3 Добавить доменные ошибки в `errors.py`: `FlowExpired` (403), `InvalidStep` (409), `InvalidOtp` (401), `OtpExpired` (410), `OtpAttemptsExceeded` (429) — проверить наследование от `RegistrationError`

## 2. Use Case verify_email_otp

- [x] 2.1 Создать `src/app/modules/registration/use_cases/verify_email_otp.py` с классом `VerifyEmailOtpUseCase` — проверить импорт и сигнатуру `execute()`
- [x] 2.2 Реализовать извлечение pre_auth из cookie (Router передаёт `pre_auth_id` в Use Case) — unit-тест с FakePreAuthApi
- [x] 2.3 Реализовать проверку состояния pre_auth (`status=active`, `step=email`) — unit-тесты: истёкшая сессия → `Err(FlowExpired)`, неверный шаг → `Err(InvalidStep)`
- [x] 2.4 Реализовать rate-limit вызов (`RateLimitPort.check("ip:otp_verify", ip)`) с фейковым портом — unit-тест: превышение лимита → `Err(RateLimitError)`
- [x] 2.5 Реализовать проверку OTP (`OtpPublicApiProtocol.verify_otp`) с фейковым портом — unit-тесты: неверный код → `Err(InvalidOtp)`, исчерпан лимит → `Err(OtpAttemptsExceeded)`, истёкший код → `Err(OtpExpired)`
- [x] 2.6 Реализовать обновление pre_auth (`PreAuthPublicApiProtocol.step_session`) с фейковым портом — unit-тест: успех → `Ok(RegistrationEmailVerifyResponse(step="phone"))`
- [x] 2.7 Реализовать обработку ошибок портов (ProviderUnavailable) — unit-тест: каждый порт возвращает ошибку → Use Case возвращает `Err(ProviderUnavailableError)`

## 3. Router эндпоинта

- [x] 3.1 Реализовать `POST /api/v1/registration/email/verify` в `router.py`: приём `OtpCodeRequest`, извлечение cookie `reg_pre_auth`, вызов Use Case — integration-тест через `TestClient`: успех возвращает `200` с телом
- [x] 3.2 Реализовать маппинг ошибок: `FlowExpired` → `403`, `InvalidStep` → `409`, `InvalidOtp` → `401`, `OtpExpired` → `410`, `OtpAttemptsExceeded` → `429`, `RateLimitError` → `429` — integration-тесты на каждый код ошибки

## 4. Public API модуля

- [x] 4.1 Расширить `RegistrationPublicApiProtocol` методом `verify_email_otp(input: OtpCodeRequest, pre_auth_id: str, ip: str) -> Result[...]` — проверить соответствие сигнатуре Use Case
- [x] 4.2 Зарегистрировать новый метод в `RegistrationPublicApi` (делегирование Use Case) — integration-тест: `module_registry.resolve()` возвращает инстанс с методом

## 5. Интеграционные тесты

- [x] 5.1 Написать integration-тест полного сценария: POST с верным кодом → 200 + step='phone' (с mock-адаптерами всех портов) — `uv run pytest tests/integration/test_registration_email_verify.py`
- [x] 5.2 Написать integration-тест неверного кода: mock OtpPort возвращает InvalidOtp → 401
- [x] 5.3 Написать integration-тест истёкшей сессии: mock PreAuthApi возвращает PreAuthExpired → 403
- [x] 5.4 Написать integration-тест неверного шага: mock PreAuthApi возвращает сессию с step='phone' → 409

## 6. Документация и проверка

- [x] 6.1 Обновить `docs/API/registration/email-verify.md` если логика изменилась в ходе реализации (спека уже написана, но могут быть уточнения)
- [x] 6.2 Запустить полный прогон тестов: `uv run pytest tests/` — все тесты проходят
- [x] 6.3 Запустить линтер и форматтер: `uv run ruff check app tests` и `uv run ruff format app tests` — без ошибок
- [x] 6.4 Запустить типизацию: `uv run pyright` — без ошибок типов
- [x] 6.5 Создать Bruno-запрос `ex-bank-api/registration/email-verify.bru` для ручного тестирования