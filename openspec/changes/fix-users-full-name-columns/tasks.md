# Tasks

## 1. Миграция

- [x] 1.1 Создать `src/alembic/versions/0006_users_name_columns.py`: ADD last_name/first_name/middle_name, перенос из full_name (split_part), DROP full_name — проверить `alembic upgrade head` + `alembic downgrade -1`

## 2. ORM и код

- [x] 2.1 `src/app/modules/identity/models.py`: заменить `full_name` на `last_name`/`first_name`/`middle_name` (Mapped, comments на русском)
- [x] 2.2 `src/app/modules/registration/use_cases/complete_registration.py`: `user_values` — три колонки вместо `full_name`
- [x] 2.3 `src/app/core/logger.py`: PII_FIELDS — `full_name` → `last_name`/`first_name`/`middle_name`

## 3. Тесты

- [x] 3.1 Обновить `tests/unit/test_identity_repository.py` (три колонки вместо full_name)
- [x] 3.2 Прогнать unit + integration тесты registration (профиль пишет три колонки)

## 4. Спеки и проверка

- [x] 4.1 `docs/API/registration/profile.md`: таблица ProfileRequest (колонки), шаг 7 (INSERT — три колонки), раздел «Расхождения» — пункт 2 → «согласовано»
- [x] 4.2 `openspec/specs/users/spec.md` — обновить (синк произойдёт при архивации; правим сразу)
- [x] 4.3 `uv run pytest tests/ -q` — все проходят
- [x] 4.4 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 4.5 `uv run pyright app/modules/identity/ app/modules/registration/ app/core/logger.py` — без новых ошибок