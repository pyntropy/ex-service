# Модуль pre_auth

Модуль-механизм (не бизнес-домен): единый механизм anonymous-сессий для
многошаговых процессов регистрации и входа. Ephemeral-состояние живёт только
в Valkey (TTL 30 мин, sliding) — в Postgres на публичных ручках ничего не
пишется (A4/A8 draft.md). Потребители — модули `registration` и `authz`
через `PreAuthPublicApiProtocol`.

## Публичная поверхность (можно импортировать извне модуля)

- `public_api.py` — `PreAuthPublicApiProtocol` (4 метода):
  - `create_session(input) -> Result[PreAuthSessionData, PreAuthError]` —
    создание сессии (type=registration/login, IP, User-Agent);
  - `get_session(pre_auth_id) -> Result[PreAuthSessionData, PreAuthError]` —
    чтение сессии с расшифрованными ПДн;
  - `step_session(input) -> Result[None, PreAuthError]` — переход state-машины;
  - `complete_session(pre_auth_id) -> Result[PreAuthSessionData, PreAuthError]` —
    завершение сессии.
  Контракт регистрируется в `ModuleRegistry` через фабрику
  `create_pre_auth_public_api()` в composition root (`main.py::wire_contracts`):
  модуль не импортирует `infrastructure/` (D-4).
- `schemas.py` — DTO: `PreAuthSession` (внутреннее представление из hash),
  `PreAuthSessionData` (публичный), `CreateSessionInput`, `StepInput`.
- `errors.py` — доменные ошибки: `PreAuthExpired` (`pre_auth_expired`),
  `InvalidStep` (`invalid_step`), `EncryptionError`, `ProviderUnavailable`.

## State-машины

- Регистрация: `email → email_verified → phone → phone_verified → completed`.
- Вход: `otp_pending → completed`.
- Переходы валидируются в Use Case `StepPreAuthSessionUseCase`
  (`state_machine.py`);repository/адаптер бизнес-логику не содержат.

## Зависимости

- Порт `PreAuthPort` (`ports.py`) — реализации во внешнем мире:
  `infrastructure/pre_auth/valkey_adapter.py` (боевой: hash `pre_auth:{id}`,
  EXPIRE 1800 на каждое действие, Fernet-шифрование email/phone) и
  `infrastructure/pre_auth/mock_adapter.py` (in-memory); выбор — env
  `AUTH_PROVIDER` (развилка только в composition root, правило 7).
- `cryptography` (Fernet) — шифрование ПДн в кеше (Q11); ключ — env
  `PRE_AUTH_ENCRYPTION_KEY` (`Settings.pre_auth_encryption_key`).
- `valkey` (официальный клиент Valkey, async) — хранилище сессий;
  DSN — env `VALKEY_URL`.
- Ядро: `core/result.py` (Result-паттерн), `core/registry.py` (ModuleRegistry).

## Примечания

- Cookie-механизм (регистрация: `reg_pre_auth`, вход: `login_pre_auth`) —
  ответственность потребителя (router registration/authz): pre_auth возвращает
  `pre_auth_id`, а cookie ставит потребитель.
- Нет `models.py`/`router.py`: сессия не является ORM-сущностью (ephemeral,
  только Valkey); HTTP-ручки создаёт потребитель. Отклонение от правила 14
  зафиксировано в design.md изменения `add-pre-auth-module`.
- ПДн (email, телефон) в логах не логируются; в Valkey хранятся только
  шифротексты (`email_enc`/`phone_enc`) — покрыто unit-тестом
  `tests/unit/modules/pre_auth/test_valkey_adapter.py`.