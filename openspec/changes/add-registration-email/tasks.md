# Tasks

## 1. Skeleton модуля registration

- [x] 1.1 Создать структуру `src/app/modules/registration/`: `__init__.py`, `router.py`, `schemas.py`, `errors.py`, `public_api.py`, `use_cases/__init__.py` — проверить, что файлы существуют и импорты работают (`uv run python -c "from app.modules.registration import router"`)
- [x] 1.2 Добавить Pydantic-схемы `EmailRequest` и `RegistrationEmailResponse` в `schemas.py` — проверить валидацию через unit-тест (`uv run pytest tests/unit/test_registration_schemas.py`)
- [x] 1.3 Определить доменные ошибки в `errors.py` (`ValidationError`, `RateLimitError`, `ProviderUnavailableError`) — проверить импорт и наследование от `DomainError`

## 2. Use Case send_email_otp

- [x] 2.1 Создать `src/app/modules/registration/use_cases/send_email_otp.py` с классом `SendEmailOtpUseCase` — проверить, что класс импортируется и имеет метод `execute()` с правильной сигнатурой
- [x] 2.2 Реализовать валидацию email (Pydantic уже делает это в router, но Use Case должен принимать DTO) — unit-тест на успешный сценарий с валидным email
- [x] 2.3 Реализовать rate-limit вызовы (`RateLimitPort.check("email", hmac_email)` и `RateLimitPort.check("ip:flows", ip)`) с фейковым портом — unit-тест: превышение лимита возвращает `Err(RateLimitError)`
- [x] 2.4 Реализовать проверку занятости email в Keycloak (`KeycloakAdminPort.find_user_by_email`) с фейковым портом — unit-тест: занятый email возвращает `Ok` без отправки OTP и логирует событие
- [x] 2.5 Реализовать создание pre_auth (`PreAuthPublicApiProtocol.create_session`) с фейковым портом — unit-тест: pre_auth создан с правильными параметрами
- [x] 2.6 Реализовать отправку email-OTP (`OtpPort.send_otp`) с фейковым портом — unit-тест: OTP отправлен, возвращается `Ok({"step": "email_otp_sent"})`
- [x] 2.7 Реализовать обработку ошибок портов (ProviderUnavailable при недоступности Keycloak/Valkey) — unit-тест: каждый порт возвращает ошибку → Use Case возвращает `Err(ProviderUnavailableError)`

## 3. Router эндпоинта

- [x] 3.1 Реализовать `POST /api/v1/registration/email` в `router.py`: приём `EmailRequest`, вызов Use Case, маппинг `Err` → HTTP-ошибки (RFC 7807) — integration-тест через `httpx.AsyncClient`: успех возвращает `201` с телом и cookie
- [ ] 3.2 Добавить установку cookie `reg_pre_auth` в ответ (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/registration) — integration-тест: проверка заголовка `Set-Cookie`
- [x] 3.3 Реализовать маппинг ошибок: `ValidationError` → `422`, `RateLimitError` → `429`, `ProviderUnavailableError` → `503` — integration-тесты на каждый код ошибки

## 4. Public API модуля

- [x] 4.1 Определить `RegistrationPublicApiProtocol` в `public_api.py` с методом `send_email_otp(dto: EmailRequest) -> Result[RegistrationEmailResponse, DomainError]` — проверить, что Protocol соответствует сигнатуре Use Case
- [x] 4.2 Зарегистрировать контракт в `ModuleRegistry` (`module_registry.register_contract(RegistrationPublicApiProtocol, instance)`) — integration-тест: `module_registry.resolve(RegistrationPublicApiProtocol)` возвращает инстанс

## 5. Интеграционные тесты

- [x] 5.1 Написать integration-тест полного сценария: POST с валидным email → 201 + cookie + pre_auth в Valkey + OTP отправлен (с mock-адаптерами всех портов) — `uv run pytest tests/integration/test_registration_email.py`
- [ ] 5.2 Написать integration-тест занятого email: mock Keycloak возвращает пользователя → 201 без отправки OTP, лог содержит `registration_email_taken`
- [ ] 5.3 Написать integration-тест rate-limit: mock RateLimitPort возвращает превышение → 429
- [ ] 5.4 Написать integration-тест недоступности Keycloak: mock порт возвращает ошибку → 503

## 6. Документация и проверка

- [ ] 6.1 Обновить `docs/API/registration/email.md` если логика изменилась в ходе реализации (спека уже написана, но могут быть уточнения)
- [x] 6.2 Запустить полный прогон тестов: `uv run pytest tests/` — все тесты проходят
- [x] 6.3 Запустить линтер и форматтер: `uv run ruff check app tests` и `uv run ruff format app tests` — без ошибок
- [x] 6.4 Запустить типизацию: `uv run pyright` — без ошибок типов (в новом коде registration; старые ошибки в тестах не связаны с этим change)