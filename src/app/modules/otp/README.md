# Модуль otp

OTP-сервис: генерация, хранение (argon2id-хеш в Valkey), проверка и resend
одноразовых кодов для верификации email/телефона. OTP привязан к pre_auth-
сессии: ключ `otp:{pre_auth_id}:{channel}` (channel = email/phone). Потребители
— модули `registration` и `authz` через `OtpPublicApiProtocol`.

## Публичная поверхность (можно импортировать извне модуля)

- `public_api.py` — `OtpPublicApiProtocol` (3 метода):
  - `send_otp(input) -> Result[None, OtpError]` — генерация кода + отправка
    (phone — SMS; email — Keycloak Verify Email, отдельный change);
  - `verify_otp(input) -> Result[None, OtpError]` — проверка кода
    (успех — запись удалена; провал — attempts++);
  - `resend_otp(input) -> Result[None, OtpError]` — перезапись записи
    (новый код, attempts=0, TTL 5 мин).
  Контракт регистрируется в `ModuleRegistry` через фабрику
  `create_otp_public_api()` в composition root (`main.py::wire_contracts`):
  модуль не импортирует `infrastructure/` (D-4).
- `schemas.py` — DTO: `OtpRecord` (code_hash, attempts, max_attempts, sent_at,
  expires_at), `SendOtpInput`, `VerifyOtpInput`, `ResendOtpInput`.
- `errors.py` — доменные ошибки: `InvalidOtpCode` (`invalid_otp_code`),
  `MaxAttemptsExceeded` (`max_attempts_exceeded`), `OtpExpired`
  (`otp_expired`), `ProviderUnavailable` (`otp_provider_unavailable`).

## Логика модуля

- Генерация кода: 6-значное число (100000–999999), `secrets` (`code.py`).
- Хеш: argon2id (`PasswordHasher(time_cost=1, memory_cost=65536,
  parallelism=1)`) — открытый код НЕ хранится (D-3).
- TTL 5 мин (жёсткий, не sliding): `EXPIRE otp:{pre_auth_id}:{channel} 300`.
- Лимит попыток: 5 (`MAX_ATTEMPTS`); после исчерпания — `MaxAttemptsExceeded`,
  требуется resend.
- Провал проверки: attempts++ (HINCRBY); успех: запись удаляется.
- Resend: перезапись записи (новый код, attempts=0, новые timestamps).

## Зависимости

- Порт `OtpPort` (`ports.py`) — хранилище OTP-записей (save/load/
  increment_attempts/delete): `infrastructure/otp/valkey_adapter.py` (боевой:
  hash + EXPIRE 300, HINCRBY) и `infrastructure/otp/mock_adapter.py`
  (in-memory); выбор — env `AUTH_PROVIDER` (развилка только в composition
  root, правило 7).
- Порт `SmsPort` (`ports.py`) — отправка SMS: `infrastructure/otp/
  mock_sms_adapter.py` (лог в Loki, без отправки; Q16 — боевой провайдер
  отдельным change при деплое).
- `argon2-cffi` — argon2id-хеш кодов.
- `valkey` (официальный клиент Valkey, async) — хранилище OTP;
  DSN — env `VALKEY_URL`.
- Ядро: `core/result.py` (Result-паттерн), `core/registry.py` (ModuleRegistry).

## Примечания

- Email-канал: код генерируется ex-service, но отправка — через Keycloak
  (Verify Email, отдельный change); в этом change SMS-порт задействован
  только для phone-канала.
- Нет `models.py`/`router.py`: OTP-запись не является ORM-сущностью
  (ephemeral, только Valkey); HTTP-ручки создаёт потребитель. Отклонение от
  правила 14 — как у `pre_auth` (см. design.md `add-pre-auth-module`).
- Открытый код не логируется и не возвращается наружу: в логах только
  `pre_auth_id`/`channel`; в Valkey — только argon2id-хеш. Покрыто unit-
  тестом `tests/unit/modules/otp/test_valkey_adapter.py`.