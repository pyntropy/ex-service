# Tasks

## 1. Код: константы TTL

- [x] 1.1 Изменить `SESSION_TTL_SECONDS` в `src/app/infrastructure/pre_auth/valkey_adapter.py` с 1800 на 600 — unit-тесты используют константу, проверить прогон
- [x] 1.2 Изменить дефолт `ttl_seconds: int = 1800` на 600 в `src/app/infrastructure/pre_auth/mock_adapter.py` — проверить docstring

## 2. Спеки и доки

- [x] 2.1 Обновить `openspec/specs/pre-auth/spec.md`: все «30 минут» → «10 минут» (сценарии создания, обновления шага, истечения TTL)
- [x] 2.2 Обновить `docs/API/registration/profile.md`: «TTL 30 мин sliding» → «TTL 10 мин sliding»
- [x] 2.3 Проверить остальные доки/спеки на упоминания TTL pre_auth (`grep -rn "30 мин\|1800" docs/ openspec/specs/`), обновить при наличии

## 3. Проверка

- [x] 3.1 Запустить тесты pre_auth: `uv run pytest tests/unit/modules/pre_auth/ tests/integration/ -q` — все проходят
- [x] 3.2 Полный прогон: `uv run pytest tests/` — все проходят
- [x] 3.3 Линтер и форматтер: `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок