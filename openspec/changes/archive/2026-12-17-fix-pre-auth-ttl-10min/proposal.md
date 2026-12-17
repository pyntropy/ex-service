# Proposal

## Why

TTL anonymous-сессий pre_auth в коде — 30 минут (`SESSION_TTL_SECONDS = 1800`), но нормативная спека регистрации (`docs/API/registration/*.md`) и design-доки шагов регистрации описывают «10 мин sliding». Расхождение между кодом и спектами: пользователь должен начинать регистрацию заново через 30 мин, а не через 10. Требуется единый TTL 10 минут во всех слоях (код + спеки + доки).

## What Changes

- Изменить `SESSION_TTL_SECONDS` в `app/infrastructure/pre_auth/valkey_adapter.py` с 1800 на 600 (10 мин)
- Изменить дефолт `ttl_seconds` в `app/infrastructure/pre_auth/mock_adapter.py` с 1800 на 600
- Обновить openspec-спеку `openspec/specs/pre-auth/spec.md`: все упоминания «30 минут» → «10 минут»
- Обновить `docs/API/registration/profile.md`: «TTL 30 мин sliding» → «TTL 10 мин sliding»
- Обновить `openspec/changes/add-registration-phone/design.md` (уже «10 мин» — проверить)
- Проверить и обновить остальные доки/спеки с упоминаниями TTL pre_auth

## Capabilities

### New Capabilities

(нет — изменение существующего поведения)

### Modified Capabilities

- `pre-auth`: Sliding TTL сессии — 10 минут вместо 30 (изменение значения TTL, поведение state-машины не меняется)

## Impact

- **Код:** `src/app/infrastructure/pre_auth/valkey_adapter.py` (константа), `src/app/infrastructure/pre_auth/mock_adapter.py` (дефолт)
- **Спеки:** `openspec/specs/pre-auth/spec.md` (значения TTL), `docs/API/registration/profile.md` (TTL в описании ошибки)
- **Тесты:** unit-тесты `tests/unit/modules/pre_auth/test_valkey_adapter.py` используют константу `SESSION_TTL_SECONDS` — не ломаются
- **Out-of-scope:** изменение state-машины регистрации, cookie-механизм, шифрование ПДн