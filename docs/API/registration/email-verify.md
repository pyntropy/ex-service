# Метод Подтверждение email-OTP

## Описание метода

| Свойство     | Значение                                                                               |
| ------------ | -------------------------------------------------------------------------------------- |
| Название     | `Подтвердить email-OTP`                                                                |
| Назначение   | Второй шаг регистрации: проверка email-OTP-кода, переданного в теле запроса, по OTP-записи pre_auth-сессии (identified по cookie `reg_pre_auth`). При успехе — переход к шагу `phone`. |
| HTTP-метод   | `POST`                                                                                 |
| Путь         | `/api/v1/registration/email/verify`                                                    |
| Content-type | `application/json`                                                                     |
| Авторизация  | `public` (cookie `reg_pre_auth`)                                                       |

## Параметры запроса

### Header, Path & Query параметры

| Вид     | Название         | Тип    | Обязательный | Описание                              |
| ------- | ---------------- | ------ | ------------ | ------------------------------------- |
| Headers | X-Request-ID     | string | Нет          | Идентификатор запроса от клиента (≤ 128 символов). Сохраняется для трассировки и возвращается в заголовке ответа; без него сервер генерирует свой |
| Path    | Отсутствуют      | —      | —            | —                                     |
| Query   | Отсутствуют      | —      | —            | —                                     |
| Body    | OtpCodeRequest   | object | Да           | 6-значный OTP-код из email            |

### OtpCodeRequest

| Объект | Свойство | Тип    | Обязательный | Описание                    |
| ------- | -------- | ------ | ------------ | --------------------------- |
| —       | code     | string | Да           | 6-значный OTP-код из email  |

### Пример запроса

```json
{
  "code": "123456 // 6-значный OTP-код, обязательный"
}
```

**Cookie:** `reg_pre_auth=<uuid_v7>` (обязательна)

## Логика работы метода

### Валидация запроса

1. Тело запроса валидируется Pydantic-моделью `OtpCodeRequest` (FastAPI — до входа в UseCase). Некорректный формат кода → ошибка `validation_error` (422).

### Обработка запроса

1. **Извлечение pre_auth из cookie:** Сервис читает cookie `reg_pre_auth` (в ней только `pre_auth_id` — OTP-код передаётся в теле запроса), находит запись `pre_auth:{pre_auth_id}` в Valkey.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.get_session(pre_auth_id)`._

2. **Проверка состояния pre_auth:** 
   - `status=active` — иначе `403 flow_expired` (pre_auth истёк или завершён).  
   - `step=email` — иначе `409 invalid_step` (пользователь перепрыгнул шаг).  
   _Технически: Use Case проверяет `session.status == "active"` и `session.step == "email"`._

3. **Rate limit попыток проверки (Valkey):** Проверка лимита проверок кода с IP: ≤ 10 попыток verify/час на IP. Превышение → `429 rate_limited` — отсекает перебор кодов до дорогих операций (Valkey-хранилище OTP).  
   _Технически: Use Case вызывает `RateLimitPort.check("ip:otp_verify", ip)`. Счётчик `ip:otp_verify` добавлен в справочник ключей rate_limit (порог 10, окно 1 час)._

4. **Проверка OTP:** Сервис проверяет запись `otp:{pre_auth_id}:email` в Valkey: TTL не истёк, `attempts < max_attempts` (5). Лимит попыток на один код — вторая линия защиты от перебора (6-значный код × 5 попыток × TTL 5 мин = перебор бесперспективен).  
   _Технически: Use Case вызывает `OtpPort.verify_otp(pre_auth_id, channel="email", code=code)`._

5. **Проверка кода (Valkey OTP-хранилище):** Сервис проверяет код argon2id-верификацией против записи `otp:{pre_auth_id}:email` в Valkey (Keycloak в проверке не участвует — код хранится локально).  
   _Технически: Use Case вызывает `OtpPublicApiProtocol.verify_otp()`, который делегирует в `OtpPort.load()` + argon2id verify._

6. **Обработка результата проверки OTP:**
   
   6.1. **Код неверный:** `attempts++`, лог в Loki; если `attempts >= max_attempts` — код «мёртв», нужен resend (шаг 1). Возврат `401 invalid_otp` или `429 otp_attempts_exceeded`.  
   _Технически: Use Case логирует событие `registration_otp_failed` и возвращает `Err`._
   
   6.2. **Код истёк (TTL 5 мин):** Возврат `410 otp_expired`.  
   _Технически: Use Case возвращает `Err(OtpExpired)`._
   
   6.3. **Код верный:** Ключ `otp:{pre_auth_id}:email` удаляется из Valkey (код больше не нужен). Переход к обновлению pre_auth.  
   _Технически: Use Case вызывает `OtpPort.verify_otp()` (успех), затем `PreAuthPublicApiProtocol.step_session()`._

7. **Обновление pre_auth (Valkey):** Сервис обновляет запись: `email_verified=true`, `step=email_verified`, sliding TTL (10 мин).  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.step_session(pre_auth_id, step="email_verified", email_verified=True)`._

8. **Формирование ответа:** Сервер возвращает `200` с телом `{ "step": "phone" }`.  
   _Технически: Use Case возвращает `Ok({"step": "phone"})`; Router формирует `RegistrationEmailVerifyResponse`._

## Параметры ответа

### 200 OK. Название модели DTO: RegistrationEmailVerifyResponse

| Объект | Свойство | Тип    | Обязательный | Описание                    |
| ------- | -------- | ------ | ------------ | --------------------------- |
| —       | step     | string | Да           | Текущий шаг: `phone`        |

### 200 OK

```json
{
  "step": "phone"
}
```

## Ошибки

Все ошибки возвращаются в едином формате (RFC 7807-подобная обёртка `error`). **Полный стандарт формата ошибок: [`docs/API/errors.md`](../errors.md)**.

### Таблица ошибок метода

| Код HTTP | Название HTTP-статуса   | error.code               | message                              | details                               |
| -------- | ----------------------- | ------------------------ | ------------------------------------ | ------------------------------------- |
| 422      | Unprocessable Entity    | `validation_error`       | Некорректные данные в запросе        | Массив: field, code, message, meta    |
| 401      | Unauthorized            | `invalid_otp`            | Неверный OTP-код                     | Отсутствуют                           |
| 403      | Forbidden               | `flow_expired`           | Сессия регистрации истекла           | Отсутствуют                           |
| 409      | Conflict                | `invalid_step`           | Недопустимый шаг регистрации         | Отсутствуют                           |
| 410      | Gone                    | `otp_expired`            | Срок действия OTP-кода истёк         | Отсутствуют                           |
| 429      | Too Many Requests       | `rate_limited`           | Превышен лимит запросов              | Отсутствуют                           |
| 429      | Too Many Requests       | `otp_attempts_exceeded`  | Превышен лимит попыток OTP           | Отсутствуют                           |
| 500      | Internal Server Error   | `internal_error`         | Внутренняя ошибка сервиса            | Отсутствуют                           |

### 401 — `invalid_otp`

Неверный OTP-код. Счётчик неудачных попыток увеличен.

```json
{
  "error": {
    "code": "invalid_otp",
    "message": "Неверный OTP-код. Проверьте код в письме.",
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

Пользователь пытается подтвердить OTP на неверном шаге (например, `step=phone` вместо `step=email`).

```json
{
  "error": {
    "code": "invalid_step",
    "message": "Недопустимый шаг регистрации.",
    "request_id": "req_8f92k1"
  }
}
```

### 410 — `otp_expired`

OTP-код истёк (TTL 5 мин жёсткий). Требуется resend (шаг 1).

```json
{
  "error": {
    "code": "otp_expired",
    "message": "Срок действия OTP-кода истёк. Запросите новый код.",
    "request_id": "req_8f92k1"
  }
}
```

### 429 — `rate_limited`

Превышен лимит попыток проверки кода с IP (≤ 10 verify-запросов/час на IP). Отсекает перебор кодов до дорогих операций.

```json
{
  "error": {
    "code": "rate_limited",
    "message": "Превышен лимит запросов. Попробуйте позже.",
    "request_id": "req_8f92k1"
  }
}
```

### 429 — `otp_attempts_exceeded`

Исчерпан лимит попыток проверки OTP (5 попыток). Код «мёртв», нужен resend.

```json
{
  "error": {
    "code": "otp_attempts_exceeded",
    "message": "Превышен лимит попыток. Запросите новый OTP-код.",
    "request_id": "req_8f92k1"
  }
}
```


