# Tasks

## 1. Подготовка

- [x] 1.1 Создать структуру `src/app/modules/rate_limit/` (ports.py, schemas.py, repository.py, use_cases/, public_api.py, README.md, __init__.py); проверить, что файлы на месте и импорты не падают

## 2. Каркас модуля

- [x] 2.1 Определить `RateLimitPort` (Protocol) в `ports.py`: методы `check_limit`, `increment`, `block`, `is_blocked`, `unblock`; проверить, что Protocol соответствует спецификациям (specs/rate-limit/spec.md)
- [x] 2.2 Определить DTO в `schemas.py`: `RateLimitOperation` (Literal), параметры для каждого метода порта; проверить, что DTO покрывают все операции из specs

## 3. Valkey-адаптер

- [x] 3.1 Реализовать `ValkeyRateLimitAdapter` в `src/app/infrastructure/rate_limit/valkey_adapter.py`: подключение к Valkey через `VALKEY_URL`, методы порта (check_limit/increment/block/is_blocked/unblock); проверить unit-тест с FakeValkey — все методы работают
- [x] 3.2 Реализовать счётчики: INCR + TTL (окно сброса); проверить unit-тест — счётчик создаётся при первом increment, TTL обновляется
- [x] 3.3 Реализовать блокировки: SET + TTL (длительность блока); проверить unit-тест — блокировка создаётся, is_blocked возвращает True, unblock удаляет
- [x] 3.4 Реализовать fail-closed: ValkeyError → ProviderUnavailable; проверить unit-тест — при недоступном Valkey возвращается Err(ProviderUnavailable)
- [x] 3.5 Реализовать `MockRateLimitAdapter` в `src/app/infrastructure/rate_limit/mock_adapter.py` для тестов; проверить, что mock соответствует поведению боевого адаптера

## 4. Use cases

- [x] 4.1 Реализовать `CheckRateLimitUseCase` в `use_cases/check_rate_limit.py`: проверка лимита (GET + сравнение с порогом); проверить unit-тест — лимит не превышен, превышен
- [x] 4.2 Реализовать `IncrementRateLimitUseCase` в `use_cases/increment_rate_limit.py`: инкремент счётчика (INCR + TTL); проверить unit-тест — счётчик создаётся/увеличивается, TTL обновляется
- [x] 4.3 Реализовать `BlockUseCase` в `use_cases/block.py`: блокировка (SET + TTL); проверить unit-тест — блокировка создаётся, is_blocked возвращает True
- [x] 4.4 Реализовать `UnblockUseCase` в `use_cases/unblock.py`: разблокировка (DEL); проверить unit-тест — блокировка удаляется, is_blocked возвращает False

## 5. Public API и регистрация

- [x] 5.1 Реализовать `RateLimitPublicApiProtocol` в `public_api.py`: методы-обёртки над use cases (async, возвращают Result[T, DomainError]); проверить, что Protocol соответствует регламенту §6
- [x] 5.2 Зарегистрировать контракт в `ModuleRegistry`: `module_registry.register_contract(RateLimitPublicApiProtocol, instance)` в `wire_contracts()` (main.py); проверить, что регистрация проходит при старте
- [x] 5.3 Реализовать `RateLimitPublicApi` (реализация Protocol) в `public_api.py`: делегирование вызовов use cases; проверить unit-тест — все методы работают

## 6. Тесты

- [x] 6.1 Написать unit-тесты для `ValkeyRateLimitAdapter`: check_limit/increment/block/is_blocked/unblock, TTL, fail-closed; проверить `uv run pytest tests/unit/modules/rate_limit/` — все тесты проходят
- [x] 6.2 Написать unit-тесты для `CheckRateLimitUseCase`: лимит не превышен, превышен, ProviderUnavailable; проверить — все тесты проходят
- [x] 6.3 Написать unit-тесты для `IncrementRateLimitUseCase`: создание/увеличение счётчика, TTL; проверить — все тесты проходят
- [x] 6.4 Написать unit-тесты для `BlockUseCase`/`UnblockUseCase`: создание/удаление блокировки, is_blocked; проверить — все тесты проходят
- [x] 6.5 Написать unit-тесты для `RateLimitPublicApi`: все методы через MockRateLimitPort; проверить — все тесты проходят

## 7. Документация и границы модуля

- [x] 7.1 Написать `README.md` для модуля `rate_limit`: описание (счётчики, пороги, блокировки, fail-closed), публичные методы (RateLimitPublicApiProtocol), зависимости (Valkey), потребители (registration, authz, middleware); проверить, что README покрывает требования регламента §14
- [x] 7.2 Добавить forbidden-контракт в `.importlinter`: модуль `rate_limit` не импортируется извне кроме `public_api`; проверить `uv run lint-imports` — контракты проходят

## 8. Интеграционная проверка

- [x] 8.1 Проверить, что модуль импортируется при старте приложения (`uv run uvicorn app.main:app` — без ошибок); проверить, что `discover_modules()` подхватывает `rate_limit`
- [x] 8.2 Запустить полный прогон тестов (`uv run pytest`) — все тесты проходят, включая существующие
- [x] 8.3 Запустить линтер и форматтер (`uv run ruff check app tests`, `uv run ruff format app tests`) — без ошибок
- [x] 8.4 Запустить типизацию (`uv run pyright`) — без новых ошибок