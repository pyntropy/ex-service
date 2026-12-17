# Tasks

## 1. DTO и Use Case

- [x] 1.1 `src/app/modules/registration/schemas.py`: поле `pre_auth_id: str | None` в `RegistrationEmailResponse` (description на русском)
- [x] 1.2 `src/app/modules/registration/use_cases/send_email_otp.py`: в успехе — `RegistrationEmailResponse(step=..., pre_auth_id=session.pre_auth_id)`; при занятом email — `pre_auth_id=None`

## 2. Роутер

- [x] 2.1 `src/app/modules/registration/router.py`: установка cookie `reg_pre_auth` (HttpOnly, Secure, SameSite=Strict, Path=/api/v1/registration) если `pre_auth_id` не None; удалить TODO

## 3. Тесты

- [x] 3.1 `tests/unit/modules/registration/test_send_email_otp_use_case.py`: проверка `pre_auth_id` в DTO (успех + занятый email)
- [x] 3.2 `tests/integration/test_registration_email.py`: Set-Cookie в ответе (успех) + отсутствие (занятый email — если есть сценарий)

## 4. Спеки и проверка

- [x] 4.1 `docs/API/registration/profile.md`: раздел «Расхождения» — пункт 3 → «согласовано»
- [x] 4.2 `uv run pytest tests/ -q` — все проходят
- [x] 4.3 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 4.4 `uv run pyright app/modules/registration/` — без ошибок