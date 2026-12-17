# Proposal

## Why

В БД (`users`) ФИО хранится единой колонкой `full_name` («Фамилия Имя») — отчество теряется (known limitation №2 в `docs/API/registration/profile.md`). Спека регистрации требует три колонки: `last_name`/`first_name`/`middle_name`. Нужна миграция + правка ORM-модели + Use Case + логгера (маскирование).

## What Changes

- Миграция `0006_users_name_columns.py`: `ALTER TABLE users ADD COLUMN last_name/first_name/middle_name`, перенос данных из `full_name` (первое слово → `last_name`, второе → `first_name`), удаление колонки `full_name`
- ORM: `app/modules/identity/models.py` — заменить `full_name` на `last_name`/`first_name`/`middle_name` (middle_name nullable)
- Use Case `complete_registration.py`: писать три колонки вместо `full_name`
- Логгер `app/core/logger.py`: PII_FIELDS — заменить `full_name` на `last_name`/`first_name`/`middle_name` (fio остаётся)
- Спеки: `openspec/specs/users/spec.md` (синк при архивации), `docs/API/registration/profile.md` (таблица ProfileRequest, шаг 7, раздел «Расхождения» — пункт 2 закрыт)

## Capabilities

### New Capabilities

(нет — изменение существующего поведения)

### Modified Capabilities

- `users`: ФИО хранится в трёх колонках `last_name`/`first_name`/`middle_name` вместо единой `full_name`; отчество сохраняется

## Impact

- **Код:** `src/app/modules/identity/models.py`, `src/app/modules/registration/use_cases/complete_registration.py`, `src/app/core/logger.py`, `src/alembic/versions/0006_users_name_columns.py`
- **Миграция:** `alembic upgrade head` (применить к локальной БД); колонка `full_name` удаляется — данные переносим в новые колонки
- **Тесты:** `tests/unit/test_identity_repository.py` (full_name → три колонки)
- **Out-of-scope:** миграция данных из production (production ещё не развёрнут), отчество в Keycloak (уже передаётся через create_user)