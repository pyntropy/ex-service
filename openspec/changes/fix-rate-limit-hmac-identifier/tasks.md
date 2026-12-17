# Tasks

## 1. Хелпер и конфиг

- [x] 1.1 Создать `src/app/core/hashing.py`: `hmac_identifier(value, key) -> str` (HMAC-SHA256 hex; без ключа — fail-open)
- [x] 1.2 `src/app/core/config.py`: `rate_limit_hmac_key: SecretStr | None = None`; `.env.example` — блок RATE_LIMIT_HMAC_KEY (в prod обязателен)

## 2. Use Cases

- [x] 2.1 `src/app/modules/registration/use_cases/send_email_otp.py`: `identifier=hmac_identifier(input.email, key)`; лог `email_hash` — реальный HMAC (вместо TODO:hmac); ключ через конструктор
- [x] 2.2 `src/app/modules/registration/use_cases/send_phone_otp.py`: `identifier=hmac_identifier(input.phone, key)`; ключ через конструктор
- [x] 2.3 `src/app/main.py`: передача `settings.rate_limit_hmac_key` в Use Cases (через public_api или конструктор)

## 3. Тесты

- [x] 3.1 `tests/unit/core/test_hashing.py`: с ключом (hex 64), без ключа (fail-open), разные значения → разные хеши
- [x] 3.2 `tests/unit/modules/registration/test_send_email_otp_use_case.py`: identifier == HMAC(email)
- [x] 3.3 `tests/unit/modules/registration/test_send_phone_otp_use_case.py`: identifier == HMAC(phone)
- [x] 3.4 `uv run pytest tests/ -q` — все проходят

## 4. Спеки и проверка

- [x] 4.1 `docs/API/registration/profile.md`: раздел «Расхождения» — пункт 5 → «согласовано»
- [x] 4.2 `openspec/specs/rate-limit/spec.md` + `registration/email-otp/spec.md`: синк MODIFIED (идентификатор — HMAC)
- [x] 4.3 `uv run ruff check app tests && uv run ruff format --check app tests` — без ошибок
- [x] 4.4 `uv run pyright app/core/hashing.py app/modules/registration/ app/main.py` — без ошибок