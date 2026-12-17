# Proposal

## Why

Регистрация и вход — многошаговые процессы, которые должны работать для неавторизованных пользователей. Состояние этих процессов (шаги, OTP-хеши, счётчики попыток) не должно попадать в Postgres — это защитит БД от перебора и ботов. Нужен единый механизм для anonymous-сессий, который переиспользуют модули `registration` и `authz`.

## What Changes

- Создать модуль `pre_auth` в `src/app/modules/pre_auth/` — модуль-механизм для anonymous-сессий.
- Реализовать порт `PreAuthPort` и Valkey-адаптер (ephemeral-состояние по TTL).
- State-машины для двух типов сессий: `registration` (email → email_verified → phone → phone_verified → completed) и `login` (otp_pending → completed).
- Public API `PreAuthPublicApiProtocol` — единая точка доступа для `registration` и `authz`.
- Cookie-механизм: `reg_pre_auth` (регистрация) и `login_pre_auth` (вход) — чтобы процессы в разных вкладках не перетёрли друг друга.
- Шифрование ПДн в кеше (Fernet, ключ из env `PRE_AUTH_ENCRYPTION_KEY`).

## Capabilities

### New Capabilities
- `pre-auth`: единый механизм anonymous-сессий для регистрации и входа — ephemeral-состояние в Valkey (sliding TTL 30 мин), state-машины, cookie, шифрование ПДн.

### Modified Capabilities
*(нет — это новый модуль, не изменяет существующие требования)*

## Impact

- **Новый модуль:** `src/app/modules/pre_auth/` (ports.py, repository.py, use_cases/, public_api.py, schemas.py, README.md).
- **Зависимости:** Valkey (уже в docker-compose), cryptography (Fernet) — добавить в `pyproject.toml`.
- **Потребители:** модули `registration` и `authz` (будущие changes) будут зависеть от `PreAuthPublicApiProtocol` через `module_registry.resolve()`.
- **Конфигурация:** новая переменная окружения `PRE_AUTH_ENCRYPTION_KEY` (Fernet-ключ).
- **Тесты:** unit-тесты для use cases и Valkey-адаптера; integration-тесты не требуются (модуль без HTTP-эндпоинтов).

## Out of Scope

- Use cases регистрации и входа (отдельные changes: `add-registration-*`, `add-authz-login`).
- OTP-сервис (change 2.2 `add-otp-service`).
- Rate-limit и IP-блоки (changes 2.3, 2.4).
- HTTP-эндпоинты (модуль `pre_auth` — внутренняя механика, без router.py).
- Keycloak-интеграция (email-OTP через Keycloak — в модуле `registration`).