# Методы API модуля registration

Регистрация — многошаговый процесс с анонимными pre_auth-сессиями в Valkey.

## Шаги регистрации

1. **Email** — запрос email-OTP  
   → [`docs/API/registration/email.md`](./email.md)

2. **Email verify** — подтверждение email-OTP  
   → [`docs/API/registration/email-verify.md`](./email-verify.md)

3. **Phone** — запрос SMS-OTP на телефон  
   → [`docs/API/registration/phone.md`](./phone.md)

4. **Phone verify** — подтверждение SMS-OTP  
   → [`docs/API/registration/phone-verify.md`](./phone-verify.md)

5. **Profile** — ФИО + пароль, создание учётки, выдача токенов  
   → [`docs/API/registration/profile.md`](./profile.md)

## Общая схема

```
[Клиент] 
   │ 1. POST /registration/email → email-OTP
   │ 2. POST /registration/email/verify → step=phone
   │ 3. POST /registration/phone → SMS-OTP
   │ 4. POST /registration/phone/verify → step=profile
   │ 5. POST /registration/profile → токены + cookie
   ▼
[Готовая учётка]
```

## Ключевые принципы

- **Анонимное состояние — только в Valkey** (pre_auth, OTP, rate-limit). В БД на публичных шагах не пишется ничего.
- **User enumeration закрыт** — занятый email/телефон даёт тот же ответ `201`, что и свободный (решение Q1).
- **State-машина** — `email → email_verified → phone → phone_verified → completed`. Пропуск шага отсевается (`409 invalid_step`).
- **Cookie `reg_pre_auth`** — HttpOnly, Secure, SameSite=Strict, Path=/api/v1/registration. Хранит `pre_auth_id` (UUID v7). Cookie ограничена путём модуля регистрации — изолирует анонимные сессии регистрации от входа (authz использует `login_pre_auth`).
- **Rate-limit** — ≤ 3 OTP-запросов/час на email/телефон, ≤ 5 pre_auth-созданий/час на IP (Valkey, fail-closed при недоступности).