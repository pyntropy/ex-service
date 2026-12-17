# Tasks

## 1. Контракт и адаптеры

- [x] 1.1 `src/app/modules/authz/ports.py`: `KeycloakTokens(sid: str | None)` — claim sid из access_token (description на русском)
- [x] 1.2 `src/app/infrastructure/keycloak/keycloak_adapter.py`: парсинг `sid` из JWT access_token (PyJWT, verify_signature=False); sid отсутствует → None
- [x] 1.3 `src/app/infrastructure/keycloak/mock_adapter.py`: `MOCK_TOKENS.sid` — фиксированный тестовый UUID

## 2. Use Case

- [x] 2.1 `src/app/modules/registration/use_cases/complete_registration.py`: password grant переносится перед транзакцией UoW; `keycloak_sid` из `tokens.sid` (UUID); sid=None → Err(ProviderUnavailableError); компенсация не меняется

## 3. Тесты

- [x] 3.1 `tests/unit/infrastructure/test_keycloak_adapter.py`: sid из JWT (тест), sid отсутствует → None (тест)
- [x] 3.2 `tests/unit/infrastructure/test_mock_adapter.py`: MOCK_TOKENS.sid
- [x] 3.3 `tests/unit/modules/registration/test_complete_registration_use_case.py`: новый порядок (password grant до UoW), keycloak_sid из tokens.sid
- [x] 3.4 `tests/integration/test_registration_profile.py`: sid пишется в auth_sessions
- [x] 3.5 `uv run pytest tests/ -q` — все проходят

## 4. Спеки и проверка

- [x] 4.1 `docs/API/registration/profile.md`: шаги 5–7 (порядок), раздел «Расхождения» — пункт 4 → «согласовано»
- [x] 4.2 `openspec/specs/registration/profile/spec.md`: синк MODIFIED (keycloak_sid из Keycloak)
- [x] 4.3 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 4.4 `uv run pyright app/modules/authz/ app/modules/registration/ app/infrastructure/keycloak/` — без ошибок