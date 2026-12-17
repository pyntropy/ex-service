# Tasks

## 1. Подготовка зависимостей

- [ ] 1.1 Добавить `argon2-cffi` в `src/pyproject.toml`; проверить `uv sync --group dev` — установка проходит без ошибок

## 2. Каркас модуля otp

- [ ] 2.1 Создать структуру `src/app/modules/otp/` (ports.py, schemas.py, repository.py, use_cases/, public_api.py, README.md, __init__.py); проверить, что файлы на месте и импорты не падают
- [ ] 2.2 Определить `OtpPort` (Protocol) в `ports.py`: методы `send`, `verify`, `resend`; проверить, что Protocol соответствует спецификациям (specs/otp-service/spec.md)
- [ ] 2.3 Определить DTO в `schemas.py`: `OtpRecord` (code_hash, attempts, max_attempts, sent_at, expires_at), входные параметры для каждого метода порта; проверить, что DTO покрывают все поля из specs

## 3. Valkey-адаптер

- [ ] 3.1 Реализовать `ValkeyOtpAdapter` в `src/app/infrastructure/otp/valkey_adapter.py`: подключение к Valkey через `VALKEY_URL`, методы порта (send/verify/resend); проверить unit-тест с FakeValkey — все методы работают
- [ ] 3.2 Реализовать генерацию кода: 6-значное число (100000–999999), argon2id-хеш; проверить unit-тест — хеш верифицируется, код не хранится в открытом виде
- [ ] 3.3 Реализовать TTL 5 мин (жёсткий, не sliding): `EXPIRE otp:{pre_auth_id}:{channel} 300` при send/resend; проверить unit-тест — TTL обновляется, истечение возвращает `otp_expired`
- [ ] 3.4 Реализовать attempts-счётчик: HINCRBY при провале verify, сброс при resend; проверить unit-тест — лимит 5 попыток, после исчерпания `max_attempts_exceeded`
- [ ] 3.5 Реализовать `MockOtpAdapter` в `src/app/infrastructure/otp/mock_adapter.py` для тестов; проверить, что mock соответствует поведению боевого адаптера

## 4. SMS-порт

- [ ] 4.1 Определить `SmsPort` (Protocol) в `src/app/modules/otp/ports.py`: метод `send(phone, code)`
- [ ] 4.2 Реализовать `MockSmsAdapter` в `src/app/infrastructure/otp/mock_sms_adapter.py`: лог в Loki, без реальной отправки; проверить unit-тест — вызов логируется

## 5. Use cases

- [ ] 5.1 Реализовать `SendOtpUseCase` в `use_cases/send_otp.py`: генерация кода, хеш, запись в Valkey, отправка через SMS-порт; проверить unit-тест — успех для email/phone каналов
- [ ] 5.2 Реализовать `VerifyOtpUseCase` в `use_cases/verify_otp.py`: argon2id verify, attempts++ при провале, удаление ключа при успехе; проверить unit-тест — успех, неверный код, лимит попыток, истёкший код
- [ ] 5.3 Реализовать `ResendOtpUseCase` в `use_cases/resend_otp.py`: перезапись записи (новый код, attempts=0, новые timestamps); проверить unit-тест — успех, старый код недействителен

## 6. Public API и регистрация

- [ ] 6.1 Реализовать `OtpPublicApiProtocol` в `public_api.py`: методы-обёртки над use cases (async, возвращают Result[T, DomainError]); проверить, что Protocol соответствует регламенту §6
- [ ] 6.2 Зарегистрировать контракт в `ModuleRegistry`: `module_registry.register_contract(OtpPublicApiProtocol, instance)` в `wire_contracts()` (main.py); проверить, что регистрация проходит при старте
- [ ] 6.3 Реализовать `OtpPublicApi` (реализация Protocol) в `public_api.py`: делегирование вызовов use cases; проверить unit-тест — все методы работают

## 7. Тесты

- [ ] 7.1 Написать unit-тесты для `ValkeyOtpAdapter`: send/verify/resend, argon2id-хеш, TTL, attempts; проверить `uv run pytest tests/unit/modules/otp/` — все тесты проходят
- [ ] 7.2 Написать unit-тесты для `SendOtpUseCase`: успех для email/phone, ошибка при истёкшем pre_auth; проверить — все тесты проходят
- [ ] 7.3 Написать unit-тесты для `VerifyOtpUseCase`: успех, неверный код, лимит попыток, истёкший код; проверить — все тесты проходят
- [ ] 7.4 Написать unit-тесты для `ResendOtpUseCase`: успех, старый код недействителен; проверить — все тесты проходят
- [ ] 7.5 Написать unit-тесты для `OtpPublicApi`: все методы через FakeOtpPort; проверить — все тесты проходят

## 8. Документация и границы модуля

- [ ] 8.1 Написать `README.md` для модуля `otp`: описание (OTP-сервис, argon2id, TTL 5 мин), публичные методы (OtpPublicApiProtocol), зависимости (Valkey, argon2-cffi), потребители (registration, authz); проверить, что README покрывает требования регламента §14
- [ ] 8.2 Добавить forbidden-контракт в `.importlinter`: модуль `otp` не импортируется извне кроме `public_api`; проверить `uv run lint-imports` — контракты проходят

## 9. Интеграционная проверка

- [ ] 9.1 Проверить, что модуль импортируется при старте приложения (`uv run uvicorn app.main:app` — без ошибок); проверить, что `discover_modules()` подхватывает `otp`
- [ ] 9.2 Запустить полный прогон тестов (`uv run pytest`) — все тесты проходят, включая существующие
- [ ] 9.3 Запустить линтер и форматтер (`uv run ruff check app tests`, `uv run ruff format app tests`) — без ошибок
- [ ] 9.4 Запустить типизацию (`uv run pyright`) — без новых ошибок