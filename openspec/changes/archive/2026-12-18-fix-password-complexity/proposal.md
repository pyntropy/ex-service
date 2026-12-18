# Proposal

## Why

Complexity-проверка пароля (цифра + заглавная + строчная + спецсимвол) не реализована: `ProfileRequest` проверяет только `min_length=12` (Pydantic), Use Case — только совпадение `password == password_confirm` (known limitation №9 в `docs/API/registration/profile.md`). Спека (`docs/API/registration/profile.md` шаг 4, `openspec/specs/registration/profile/spec.md`) требует complexity-проверку: пароль без цифры/заглавной/строчной/спецсимвола → `400 weak_password`.

## What Changes

- `src/app/modules/registration/use_cases/complete_registration.py`: complexity-проверка перед сравнением паролей — пароль MUST содержать цифру + заглавную + строчную букву + спецсимвол; провал → `Err(WeakPasswordError())` (до создания пользователя в Keycloak, без транзакции UoW)
- Хелпер в том же Use Case (не выносим в core — одно место использования, нет premature abstraction)
- Тесты: unit (password без цифры / без заглавной / без строчной / без спецсимвола → Err(WeakPasswordError), до создания пользователя; валидный пароль → успех), integration (400 weak_password на complexity-пароль через роутер)
- Спеки: `docs/API/registration/profile.md` (пункт 9 «Расхождения» закрыт; шаг 4 — complexity описан), `openspec/specs/registration/profile/spec.md` (MODIFIED-дельта)

## Capabilities

### New Capabilities

(нет — изменение существующего поведения)

### Modified Capabilities

- `registration/profile`: complexity-проверка пароля в Use Case (до создания пользователя)

## Impact

- **Код:** `src/app/modules/registration/use_cases/complete_registration.py`
- **Тесты:** `tests/unit/modules/registration/test_complete_registration_use_case.py`, `tests/integration/test_registration_profile.py`
- **Спеки:** `docs/API/registration/profile.md` (пункт 9 закрыт, шаг 4), `openspec/specs/registration/profile/spec.md` (синк при архивации)
- **Out-of-scope:** complexity в authz/login (существующие пароли не проверяются — отдельный flow), ротация/истечение пароля