# Метод Завершение регистрации: профиль и пароль

## Описание метода

| Свойство     | Значение                                                              |
| ------------ | --------------------------------------------------------------------- |
| Название     | `Завершить регистрацию`                                               |
| Назначение   | Пятый и финальный шаг регистрации: валидация ФИО и пароля, создание пользователя в Keycloak, запись в БД (users + auth_sessions), выдача токенов. |
| HTTP-метод   | `POST`                                                                |
| Путь         | `/api/v1/registration/profile`                                        |
| Content-type | `application/json`                                                    |
| Авторизация  | `public` (cookie `reg_pre_auth`)                                      |

## Параметры запроса

### Header, Path & Query параметры

| Вид     | Название          | Тип    | Обязательный | Описание                              |
| ------- | ----------------- | ------ | ------------ | ------------------------------------- |
| Headers | X-Request-ID     | string | Нет          | Идентификатор запроса от клиента (≤ 128 символов). Сохраняется для трассировки и возвращается в заголовке ответа; без него сервер генерирует свой |
| Path    | Отсутствуют       | —      | —            | —                                     |
| Query   | Отсутствуют       | —      | —            | —                                     |
| Body    | ProfileRequest    | object | Да           | ФИО и пароль пользователя             |

### ProfileRequest

| Объект       | Свойство        | Тип    | Обязательный | Описание                                      |
| ------------- | --------------- | ------ | ------------ | --------------------------------------------- |
| —             | last_name       | string | Да           | Фамилия (только буквы/дефисы/пробелы, ≤ 128) |
| —             | first_name      | string | Да           | Имя (только буквы/дефисы/пробелы, ≤ 128)     |
| —             | middle_name     | string | Нет          | Отчество (опционально, ≤ 128)                |
| —             | password        | string | Да           | Пароль (≥ 12 символов, complexity)           |
| —             | password_confirm| string | Да           | Подтверждение пароля (должно совпадать)      |

### Пример запроса

```json
{
  "last_name": "Иванов // фамилия, обязательная, только буквы/дефисы/пробелы",
  "first_name": "Иван // имя, обязательное, только буквы/дефисы/пробелы",
  "middle_name": "Иванович // отчество, опционально",
  "password": "Str0ngP@ssw0rd! // пароль, ≥ 12 символов, complexity (цифра + заглавная + строчная + спецсимвол)",
  "password_confirm": "Str0ngP@ssw0rd! // подтверждение пароля, должно совпадать с password"
}
```

**Cookie:** `reg_pre_auth=<uuid_v7>` (обязательна)

## Логика работы метода

### Валидация запроса

1. Тело запроса валидируется Pydantic-моделью `ProfileRequest` (FastAPI — до входа в UseCase). Некорректный формат ФИО или пароля → ошибка `validation_error` (422).

### Обработка запроса

1. **Извлечение pre_auth из cookie:** Сервис читает cookie `reg_pre_auth` (в ней только `pre_auth_id`; личные данные и код — не в cookie), находит запись `pre_auth:{pre_auth_id}` в Valkey.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.get_session(pre_auth_id)`._

2. **Проверка состояния pre_auth:** 
   - `status=active` — иначе `403 flow_expired`.  
   - `step=phone_verified` — иначе `409 invalid_step` (email или телефон ещё не подтверждены).  
   _Технически: Use Case проверяет `session.status == "active"` и `session.step == "phone_verified"`._

3. **Валидация ФИО:** Проверка каждого поля: только буквы/дефисы/пробелы, ≤ 128 символов, без цифр; суммарная длина ≤ 256.  
   _Технически: Use Case вызывает валидатор ФИО (regex + длина)._

4. **Валидация пароля:** Проверка: ≥ 12 и ≤ 128 символов; complexity (цифра + заглавная + строчная + спецсимвол); `password == password_confirm`. Провал → `400 weak_password`.  
   _Технически: Use Case вызывает валидатор пароля (regex + complexity)._

5. **Расшифровка ПДн из pre_auth:** Сервис читает `email_enc` и `phone_enc` из Valkey, расшифровывает (Fernet, ключ из env).  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.get_session()`, затем decrypt email/phone._

6. **Создание пользователя в Keycloak (admin API):** Сервис вызывает Keycloak: `POST /users` (username=email, `firstName`, `lastName`, `emailVerified=true`, attributes: `middle_name`, `phone`, `phone_verified`) → `PUT /users/{id}/credentials` (пароль).  
   _Технически: Use Case вызывает `KeycloakAdminPort.create_user()` и `KeycloakAdminPort.set_password()`._

7. **Транзакция UoW (Postgres) — единственная запись в БД за всю регистрацию:**
   - `INSERT users` (keycloak_user_id, `last_name`, `first_name`, `middle_name`, email, телефон, `status=pending_verification`);
   - `INSERT auth_sessions` (user_id, device_info, expires_at, `keycloak_sid`);
   - `INSERT outbox` (event_type=`UserRegisteredEvent`, payload — user_id, email, device_info, `created_at`, `published_at=NULL`).  
   _Технически: Use Case открывает `async with uow:`, выполняет repository-операции (включая запись события в outbox — в той же транзакции), `uow.commit()`._

8. **Обновление pre_auth (Valkey):** Сервис помечает pre_auth как `completed`.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.complete_session(pre_auth_id)`._

9. **Асинхронный audit-событие (transactional outbox):** Событие `UserRegisteredEvent` **не публикуется в request-path**. Оно уже записано в таблицу `outbox` в шаге 7 (в той же транзакции с `users`/`auth_sessions` — событие либо фиксируется атомарно с данными, либо не фиксируется вовсе). Фоновый outbox-воркер (Celery) забирает unpublish-нутые события из `outbox` и публикует их в event bus; обработчик аудита (`audit/event_handlers.py`) асинхронно пишет `audit_logs`. При падении события не теряются: воркер повторит публикацию (at-least-once).  
   _Технически: Use Case не трогает event bus; публикацию обеспечивает outbox-воркер по расписанию (см. draft.md §6.3)._

10. **Получение токенов (password grant):** Сервис вызывает Keycloak password grant для получения access/refresh токенов.  
    _Технически: Use Case вызывает `KeycloakPort.authenticate(email, password)`._

11. **Установка cookie:** Сервер устанавливает HttpOnly cookie `refresh_token` (Secure, SameSite=Strict, Path=/api/v1/authz).  
    _Технически: Use Case возвращает refresh_token; Router устанавливает cookie в ответе._

12. **Формирование ответа:** Сервер возвращает `201` с телом `{ "user": {...}, "access_token", "expires_in" }` + cookie.  
    _Технически: Use Case возвращает `Ok({"user": {...}, "access_token": ..., "expires_in": ...})`; Router формирует `RegistrationProfileResponse`._

### Компенсация при сбое БД (Keycloak ≠ Postgres)

Если транзакция БД упала после создания пользователя в Keycloak:
1. Удалить пользователя Keycloak (best-effort, admin API).
2. Если компенсация упала — pre_auth `failed` + лог + ИБ-алерт + ручной разбор (решение Q12).  
   _Технически: Use Case ловит исключение БД, вызывает `KeycloakAdminPort.delete_user()` (best-effort), при сбое — `PreAuthPublicApiProtocol.fail_session()`._

## Параметры ответа

### 201 Created. Название модели DTO: RegistrationProfileResponse

| Объект | Свойство      | Тип    | Обязательный | Описание                                      |
| ------- | ------------- | ------ | ------------ | --------------------------------------------- |
| —       | user          | object | Да           | Профиль пользователя                          |
| —       | access_token  | string | Да           | Токен доступа (JWT)                           |
| —       | expires_in    | int    | Да           | Время жизни access-токена, секунд             |

### user (вложенный объект)

| Свойство        | Тип    | Обязательный | Описание                          |
| --------------- | ------ | ------------ | --------------------------------- |
| id              | uuid   | Да           | ID пользователя                   |
| email           | string | Да           | Email                             |
| phone           | string | Да           | Телефон (E.164)                   |
| last_name       | string | Да           | Фамилия                           |
| first_name      | string | Да           | Имя                               |
| middle_name     | string | Нет          | Отчество                          |
| status          | string | Да           | Статус: `pending_verification`    |

### 201 Created. Пример ответа

```json
{
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "email": "user@company.ru",
    "phone": "+79991234567",
    "last_name": "Иванов",
    "first_name": "Иван",
    "middle_name": "Иванович",
    "status": "pending_verification"
  },
  "access_token": "eyJhbGciOiJSUzI1NiIs...",
  "expires_in": 300
}
```

**Set-Cookie:** `refresh_token=<jwt>; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/authz`

## Ошибки

Все ошибки возвращаются в едином формате (RFC 7807-подобная обёртка `error`). **Полный стандарт формата ошибок: [`docs/API/errors.md`](../errors.md)**.

### Таблица ошибок метода

| Код HTTP | Название HTTP-статуса   | error.code             | message                              | details                               |
| -------- | ----------------------- | ---------------------- | ------------------------------------ | ------------------------------------- |
| 422      | Unprocessable Entity    | `validation_error`     | Некорректные данные в запросе        | Массив: field, code, message, meta    |
| 400      | Bad Request             | `weak_password`        | Слабый пароль                        | Отсутствуют                           |
| 403      | Forbidden               | `flow_expired`         | Сессия регистрации истекла           | Отсутствуют                           |
| 409      | Conflict                | `invalid_step`         | Недопустимый шаг регистрации         | Отсутствуют                           |
| 503      | Service Unavailable     | `provider_unavailable` | Сервис временно недоступен           | Отсутствуют                           |
| 500      | Internal Server Error   | `internal_error`       | Внутренняя ошибка сервиса            | Отсутствуют                           |

### 400 — `weak_password`

Пароль не соответствует требованиям: < 12 символов, нет complexity (цифра + заглавная + строчная + спецсимвол), или `password != password_confirm`.

```json
{
  "error": {
    "code": "weak_password",
    "message": "Пароль должен содержать минимум 12 символов, цифру, заглавную и строчную буквы, спецсимвол.",
    "request_id": "req_8f92k1"
  }
}
```

### 403 — `flow_expired`

Pre_auth-сессия истекла (TTL 10 мин sliding) или завершена. Пользователь должен начать регистрацию заново.

```json
{
  "error": {
    "code": "flow_expired",
    "message": "Сессия регистрации истекла. Начните регистрацию заново.",
    "request_id": "req_8f92k1"
  }
}
```

### 409 — `invalid_step`

Пользователь пытается завершить регистрацию на неверном шаге (email или телефон ещё не подтверждены).

```json
{
  "error": {
    "code": "invalid_step",
    "message": "Недопустимый шаг регистрации. Сначала подтвердите email и телефон.",
    "request_id": "req_8f92k1"
  }
}
```

### 503 — `provider_unavailable`

Keycloak или Valkey недоступен. Публичные ручки в fail-closed (решение Q15).

```json
{
  "error": {
    "code": "provider_unavailable",
    "message": "Сервис временно недоступен. Попробуйте позже.",
    "request_id": "req_8f92k1"
  }
}
```

### 500 — `internal_error`

Ошибка при создании пользователя в Keycloak или записи в БД. Если БД упала — компенсация: удаление пользователя Keycloak (best-effort).

```json
{
  "error": {
    "code": "internal_error",
    "message": "Внутренняя ошибка сервиса. Попробуйте позже.",
    "request_id": "req_8f92k1"
  }
}
```


