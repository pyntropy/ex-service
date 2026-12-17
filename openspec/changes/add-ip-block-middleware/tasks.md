# Tasks

## 1. Каркас middleware

- [ ] 1.1 Создать `src/app/core/middleware/ip_block.py`: класс `IpBlockMiddleware` (pure-ASGI: `__init__(app)` + `async __call__(scope, receive, send)`); проверить, что файл импортируется без ошибок
- [ ] 1.2 Реализовать извлечение IP: X-Forwarded-For (первый IP) → request.client.host → None; проверить unit-тест — IP извлекается корректно
- [ ] 1.3 Реализовать проверку path запроса: список публичных ручек (`PUBLIC_PATHS: list[str]`); проверить unit-тест — path определяется корректно

## 2. Интеграция с rate_limit

- [ ] 2.1 Реализовать вызов `RateLimitPublicApiProtocol.is_blocked("ip", ip)`: получить контракт из `ModuleRegistry`; проверить unit-тест — вызов происходит
- [ ] 2.2 Реализовать обработку результатов: `Ok(True)` → 429, `Ok(False)` → пропустить, `Err(IpBlocked)` → 429, `Err(ProviderUnavailable)` → 503; проверить unit-тест — все ветки работают
- [ ] 2.3 Реализовать fail-closed: `Err(ProviderUnavailable)` → 503; проверить unit-тест — при недоступном Valkey возвращается 503

## 3. Регистрация в main.py

- [ ] 3.1 Зарегистрировать middleware в `main.py`: `app.add_middleware(IpBlockMiddleware)` сразу после создания `app`; проверить, что middleware добавляется при старте
- [ ] 3.2 Обновить `core/middleware/__init__.py`: реэкспорт `IpBlockMiddleware`; проверить, что импорт работает

## 4. Тесты

- [ ] 4.1 Написать unit-тесты для `IpBlockMiddleware`: IP не заблокирован → пропустить, IP заблокирован → 429, path вне списка → пропустить; проверить `uv run pytest tests/unit/core/middleware/` — все тесты проходят
- [ ] 4.2 Написать unit-тесты для извлечения IP: X-Forwarded-For, request.client.host, IP не извлечён; проверить — все тесты проходят
- [ ] 4.3 Написать unit-тесты для fail-closed: Valkey недоступен → 503; проверить — все тесты проходят

## 5. Документация

- [ ] 5.1 Написать комментарий в `ip_block.py`: описание middleware, список публичных ручек, fail-closed; проверить, что комментарий покрывает все сценарии
- [ ] 5.2 Обновить `README.md` модуля `rate_limit`: добавить упоминание middleware `ip_block` как потребителя `RateLimitPublicApiProtocol`; проверить, что README покрывает все потребители

## 6. Интеграционная проверка

- [ ] 6.1 Проверить, что middleware работает при старте приложения (`uv run uvicorn app.main:app` — без ошибок); проверить, что `IpBlockMiddleware` добавляется в стек
- [ ] 6.2 Запустить полный прогон тестов (`uv run pytest`) — все тесты проходят, включая существующие
- [ ] 6.3 Запустить линтер и форматтер (`uv run ruff check app tests`, `uv run ruff format app tests`) — без ошибок
- [ ] 6.4 Запустить типизацию (`uv run pyright`) — без новых ошибок