# Tasks

## 1. Use Case

- [x] 1.1 `src/app/modules/registration/use_cases/complete_registration.py`: `_check_password_complexity(password) -> bool` (цифра + заглавная + строчная + спецсимвол); проверка в шаге 3 до создания пользователя; провал → `Err(WeakPasswordError())` + лог `registration_weak_password` (без пароля)

## 2. Тесты

- [x] 2.1 `tests/unit/modules/registration/test_complete_registration_use_case.py`: пароль без цифры / без заглавной / без строчной / без спецсимвола → `Err(WeakPasswordError)`, `keycloak_admin.calls == []`
- [x] 2.2 `tests/integration/test_registration_profile.py`: complexity-пароль (нет заглавной/спец) → 400 weak_password через роутер
- [x] 2.3 `uv run pytest tests/ -q` — все проходят

## 3. Спеки и проверка

- [x] 3.1 `docs/API/registration/profile.md`: раздел «Расхождения» — пункт 9 → «согласовано»; шаг 4 — complexity описан (Use Case, до создания пользователя)
- [x] 3.2 `openspec/specs/registration/profile/spec.md`: синк MODIFIED (complexity в Use Case)
- [x] 3.3 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 3.4 `uv run pyright app/modules/registration/use_cases/complete_registration.py` — без ошибок