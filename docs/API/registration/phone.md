# Метод Запрос SMS-OTP на телефон

## Описание метода

| Свойство     | Значение                                                              |
| ------------ | --------------------------------------------------------------------- |
| Название     | `Запросить SMS-OTP на телефон`                                         |
| Назначение   | Третий шаг регистрации: проверка телефона в Keycloak, обновление pre_auth, отправка SMS-OTP. |
| HTTP-метод   | `POST`                                                                |
| Путь         | `/api/v1/registration/phone`                                          |
| Content-type | `application/json`                                                    |
| Авторизация  | `public` (cookie `reg_pre_auth`)                                      |

## Параметры запроса

### Header, Path & Query параметры

| Вид     | Название      | Тип    | Обязательный | Описание                     |
| ------- | ------------- | ------ | ------------ | ---------------------------- |
| Headers | X-Request-ID     | string | Нет          | Идентификатор запроса от клиента (≤ 128 символов). Сохраняется для трассировки и возвращается в заголовке ответа; без него сервер генерирует свой |
| Path    | Отсутствуют   | —      | —            | —                            |
| Query   | Отсутствуют   | —      | —            | —                            |
| Body    | PhoneRequest  | object | Да           | Телефон пользователя (E.164) |

### PhoneRequest

| Объект | Свойство | Тип    | Обязательный | Описание                          |
| ------- | -------- | ------ | ------------ | --------------------------------- |
| —       | phone    | string | Да           | Телефон в формате E.164 (+7...)   |

### Пример запроса

```json
{
  "phone": "+79991234567 // телефон в формате E.164, обязательный"
}
```

**Cookie:** `reg_pre_auth=<uuid_v7>` (обязательна)

## Логика работы метода

### Валидация запроса

1. Тело запроса валидируется Pydantic-моделью `PhoneRequest` (FastAPI — до входа в UseCase). Некорректный формат E.164 → ошибка `validation_error` (422).

### Обработка запроса

1. **Извлечение pre_auth из cookie:** Сервис читает cookie `reg_pre_auth` (в ней только `pre_auth_id`; личные данные и код — не в cookie), находит запись `pre_auth:{pre_auth_id}` в Valkey.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.get_session(pre_auth_id)`._

2. **Проверка состояния pre_auth:** 
   - `status=active` — иначе `403 flow_expired`.  
   - `step=email_verified` — иначе `409 invalid_step` (email ещё не подтверждён).  
   _Технически: Use Case проверяет `session.status == "active"` и `session.step == "email_verified"`._

3. **Rate-limit (Valkey):** Проверка лимитов: ≤ 3 OTP-запросов/час на телефон (по `HMAC_PHONE`). Превышение → `429 rate_limited`.  
   _Технически: Use Case вызывает `RateLimitPort.check("phone", hmac_phone)`._

4. **Проверка занятости телефона в Keycloak:** Сервис вызывает Keycloak admin API для проверки существования пользователя с данным телефоном.  
   _Технически: Use Case вызывает `KeycloakAdminPort.find_user_by_phone(phone)`._

5. **Обработка результата проверки телефона:**
   
   5.1. **Телефон занят:** Сервис не отправляет SMS, но возвращает тот же ответ, что и при успехе (`201` с телом `{ "step": "phone_otp_sent" }`). Факт занятости логируется для ИБ-аналитики (user enumeration закрыт — решение Q1).  
   _Технически: Use Case логирует событие `registration_phone_taken` и возвращает `Ok` без отправки SMS._
   
   5.2. **Телефон свободен:** Переход к обновлению pre_auth и отправке SMS.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.step_session()`._

6. **Обновление pre_auth (Valkey):** Сервис обновляет запись: `phone_enc` (Fernet-шифрование), `step=phone`, sliding TTL.  
   _Технически: Use Case вызывает `PreAuthPublicApiProtocol.step_session(pre_auth_id, step="phone", phone=phone)`._

7. **Отправка SMS-OTP (ex-service → SMS-шлюз):** Сервис генерирует OTP-код, хранит хеш в Valkey (`otp:{pre_auth_id}:phone`) и отправляет SMS через шлюз.  
   _Технически: Use Case вызывает `OtpPort.send_otp(pre_auth_id, channel="phone")`, который делегирует в `SmsPort.send_sms(phone, code)`. Выбор адаптера — через `config.py` (env-переменная `SMS_PROVIDER`):_

   7.1. **`SMS_PROVIDER=mock`** (dev-режим, сейчас): mock-адаптер не отправляет реальные SMS, а логирует код в Loki и возвращает `Ok`.  
   _Технически: Use Case регистрирует mock-адаптер через `SmsPort` (через `config.py`). Код OTP доступен для ручного тестирования в логах._

   7.2. **`SMS_PROVIDER=provider`** (prod, отдельный change при деплое): боевой SMS-провайдер (внешний шлюз, API-ключи, retry при сбое).  
   _Технически: Use Case регистрирует боевой адаптер через `SmsPort` (через `config.py`). Адаптер вызывает API провайдера, при ошибке — retry (Celery), при недоступности — `503 provider_unavailable` (fail-closed)._

8. **Формирование ответа:** Сервер возвращает `201` с телом `{ "step": "phone_otp_sent" }`.  
   _Технически: Use Case возвращает `Ok({"step": "phone_otp_sent"})`; Router формирует `RegistrationPhoneResponse`._

## Параметры ответа

### 201 Created. Название модели DTO: RegistrationPhoneResponse

| Объект | Свойство | Тип    | Обязательный | Описание                    |
| ------- | -------- | ------ | ------------ | --------------------------- |
| —       | step     | string | Да           | Текущий шаг: `phone_otp_sent` |

### 201 Created. Пример ответа

```json
{
  "step": "phone_otp_sent"
}
```

## Ошибки

Все ошибки возвращаются в едином формате (RFC 7807-подобная обёртка `error`). **Полный стандарт формата ошибок: [`docs/API/errors.md`](../errors.md)**.

### Таблица ошибок метода

| Код HTTP | Название HTTP-статуса   | error.code             | message                              | details                               |
| -------- | ----------------------- | ---------------------- | ------------------------------------ | ------------------------------------- |
| 422      | Unprocessable Entity    | `validation_error`     | Некорректные данные в запросе        | Массив: field, code, message, meta    |
| 403      | Forbidden               | `flow_expired`         | Сессия регистрации истекла           | Отсутствуют                           |
| 409      | Conflict                | `invalid_step`         | Недопустимый шаг регистрации         | Отсутствуют                           |
| 429      | Too Many Requests       | `rate_limited`         | Превышен лимит запросов              | Отсутствуют                           |
| 503      | Service Unavailable     | `provider_unavailable` | Сервис временно недоступен           | Отсутствуют                           |
| 500      | Internal Server Error   | `internal_error`       | Внутренняя ошибка сервиса            | Отсутствуют                           |

### 422 — FastAPI-валидация `PhoneRequest`

Возвращается автоматически при провале валидации (некорректный формат E.164, отсутствие поля). Формат — стандартный FastAPI (целевой — см. `docs/API/errors.md`).

**Пример ошибки:**

```json
{
  "error": {
    "code": "validation_error",
    "message": "Некорректные данные в запросе.",
    "request_id": "req_8f92k1",
    "details": [
      {
        "field": "phone",
        "code": "INVALID_FORMAT",
        "message": "Некорректный формат номера телефона. Ожидается E.164 (+7...)."
      }
    ]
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

Пользователь пытается запросить SMS на неверном шаге (email ещё не подтверждён).

```json
{
  "error": {
    "code": "invalid_step",
    "message": "Недопустимый шаг регистрации. Сначала подтвердите email.",
    "request_id": "req_8f92k1"
  }
}
```

### 429 — `rate_limited`

Превышен rate-limit: ≤ 3 OTP-запросов/час на телефон.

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

Keycloak, Valkey или SMS-шлюз недоступен. Публичные ручки в fail-closed (решение Q15).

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

Непредвиденная ошибка (баг, упала БД при обновлении pre_auth, ошибка сериализации). Возвращается глобальным exception handler.

```json
{
  "error": {
    "code": "internal_error",
    "message": "Внутренняя ошибка сервиса. Попробуйте позже.",
    "request_id": "req_8f92k1"
  }
}
```


