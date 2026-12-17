# Метод Запрос email-OTP

## Описание метода

| Свойство     | Значение                                                              |
| ------------ | --------------------------------------------------------------------- |
| Название     | `Запросить email-OTP`                                                  |
| Назначение   | Первый шаг регистрации: проверка email в Keycloak, создание pre_auth-сессии, отправка email-OTP. Защита от перебора через rate-limit. |
| HTTP-метод   | `POST`                                                                |
| Путь         | `/api/v1/registration/email`                                          |
| Content-type | `application/json`                                                    |
| Авторизация  | `public`                                                              |

## Параметры запроса

### Header, Path & Query параметры

| Вид     | Название     | Тип    | Обязательный | Описание           |
| ------- | ------------ | ------ | ------------ | ------------------ |
| Headers | X-Request-ID     | string | Нет          | Идентификатор запроса от клиента (≤ 128 символов). Сохраняется для трассировки и возвращается в заголовке ответа; без него сервер генерирует свой |
| Path    | Отсутствуют  | —      | —            | —                  |
| Query   | Отсутствуют  | —      | —            | —                  |
| Body    | EmailRequest | object | Да           | Email пользователя |

### EmailRequest

| Объект | Свойство | Тип    | Обязательный | Описание                          |
| ------- | -------- | ------ | ------------ | --------------------------------- |
| —       | email    | string | Да           | Email пользователя (RFC 5322)    |

### Пример запроса

```json
{
  "email": "user@company.ru // email пользователя, обязательный, валидный формат"
}
```

## Логика работы метода

### Валидация запроса

1. Тело запроса валидируется Pydantic-моделью `EmailRequest` (FastAPI — до входа в UseCase). Некорректный формат email → ошибка `validation_error` (422).

### Обработка запроса

1. **Rate-limit (Valkey):** Проверка лимитов: ≤ 3 OTP-запросов/час на email (по `HMAC_EMAIL`); ≤ 5 pre_auth-созданий/час на IP. Превышение → `429 rate_limited`.  
   _Технически: Use Case вызывает `RateLimitPort.check("email", hmac_email)` и `RateLimitPort.check("ip:flows", ip)`._

2. **Проверка занятости email в Keycloak:** Сервис вызывает Keycloak admin API для проверки существования пользователя с данным email.  
   _Технически: Use Case вызывает `KeycloakAdminPort.find_user_by_email(email)`._

3. **Обработка результата проверки email:**
   
   3.1. **Email занят:** Сервис не отправляет OTP, но возвращает тот же ответ, что и при успехе (`201` с телом `{ "step": "email_otp_sent" }`). Факт занятости логируется для ИБ-аналитики (user enumeration закрыт — решение Q1).  
   _Технически: Use Case логирует событие `registration_email_taken` и возвращает `Ok` без отправки OTP._
   
   3.2. **Email свободен:** Переход к созданию pre_auth и отправке OTP.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.create_session()`._

4. **Создание pre_auth-сессии (Valkey):** Сервис создаёт запись `pre_auth:{pre_auth_id}` в Valkey: `type=registration`, `step=email`, `email_enc` (Fernet-шифрование), IP, UA, TTL 10 мин sliding.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.create_session(type="registration", email=email, ip=ip, user_agent=ua)`._

5. **Установка cookie:** Сервер устанавливает HttpOnly cookie `reg_pre_auth` с `pre_auth_id`. Cookie доступна только на эндпоинтах модуля регистрации (`Path=/api/v1/registration`) — это изолирует анонимные pre_auth-сессии регистрации от других модулей (authz использует отдельную cookie `login_pre_auth`).  
   _Технически: Use Case возвращает `pre_auth_id`; Router устанавливает cookie в ответе с Path=/api/v1/registration._

6. **Отправка email-OTP (EmailPort):** Сервис отправляет email-OTP через email-порт: mock — код логируется в Loki (EMAIL_PROVIDER=mock, дефолт); smtp — реальная отправка через SMTP (EMAIL_PROVIDER=smtp).  
   _Технически: Use Case вызывает `OtpPublicApiProtocol.send_otp(pre_auth_id, channel="email")`; Use Case otp генерирует код, хранит в Valkey и отправляет через `EmailPort` (mock/smtp)._

7. **Формирование ответа:** Сервер возвращает `201` с телом `{ "step": "email_otp_sent" }` + cookie.  
   _Технически: Use Case возвращает `Ok({"step": "email_otp_sent"})`; Router формирует `RegistrationEmailResponse`._

## Параметры ответа

### 201 Created. Название модели DTO: RegistrationEmailResponse

| Объект | Свойство | Тип    | Обязательный | Описание                                      |
| ------- | -------- | ------ | ------------ | --------------------------------------------- |
| —       | step     | string | Да           | Текущий шаг: `email_otp_sent`                 |

### 201 Created

```json
{
  "step": "email_otp_sent"
}
```

**Set-Cookie:** `reg_pre_auth=<uuid_v7>; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/registration`

## Ошибки

Все ошибки возвращаются в едином формате (RFC 7807-подобная обёртка `error`). **Полный стандарт формата ошибок: [`docs/API/errors.md`](../errors.md)**.

### Таблица ошибок метода

| Код HTTP | Название HTTP-статуса   | error.code             | message                              | details                               |
| -------- | ----------------------- | ---------------------- | ------------------------------------ | ------------------------------------- |
| 422      | Unprocessable Entity    | `validation_error`     | Некорректные данные в запросе        | Массив: field, code, message, meta    |
| 429      | Too Many Requests       | `rate_limited`         | Превышен лимит запросов              | Отсутствуют                           |
| 503      | Service Unavailable     | `provider_unavailable` | Сервис временно недоступен           | Отсутствуют                           |
| 500      | Internal Server Error   | `internal_error`       | Внутренняя ошибка сервиса            | Отсутствуют                           |

### 422 — FastAPI-валидация `EmailRequest`

Возвращается автоматически при провале валидации (некорректный формат email, отсутствие поля). Формат — стандартный FastAPI (целевой — см. `docs/API/errors.md`).


```json
{
  "error": {
    "code": "validation_error",
    "message": "Некорректные данные в запросе.",
    "request_id": "req_8f92k1",
    "details": [
      {
        "field": "email",
        "code": "INVALID_FORMAT",
        "message": "Некорректный формат электронной почты."
      }
    ]
  }
}
```

### 429 — `rate_limited`

Превышен rate-limit: ≤ 3 OTP-запросов/час на email или ≤ 5 pre_auth-созданий/час на IP.

```json
{
  "error": {
    "code": "rate_limited",
    "message": "Превышен лимит запросов. Попробуйте позже.",
    "request_id": "req_8f92k1"
  }
}
```

### 503 — `provider_unavailable`

Keycloak, Valkey или email-провайдер (SMTP) недоступен. Публичные ручки в fail-closed (решение Q15).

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

Непредвиденная ошибка (баг, упала БД при создании pre_auth, ошибка сериализации). Возвращается глобальным exception handler.

```json
{
  "error": {
    "code": "internal_error",
    "message": "Внутренняя ошибка сервиса. Попробуйте позже.",
    "request_id": "req_8f92k1"
  }
}
```


