# Design

## Context

Модуль `registration` уже создан (changes `add-registration-email`, `add-registration-email-verify`). Третий шаг регистрации — запрос SMS-OTP на телефон — расширяет этот модуль новым Use Case и эндпоинтом.

Зависимости от других модулей:
- `pre_auth` — чтение сессии (`get_session`) и обновление шага (`step_session`)
- `rate_limit` — проверка лимита SMS-запросов на телефон (`phone`)
- `otp` — отправка SMS-OTP (`send_otp`)
- `KeycloakAdminPort` — проверка занятости телефона (`find_user_by_phone`)

## Goals / Non-Goals

**Goals:**
- Реализовать третий шаг регистрации: извлечение pre_auth из cookie → проверка состояния → rate-limit → проверка телефона → обновление pre_auth → отправка SMS-OTP
- Обработать все сценарии ошибок: неверный шаг, истёкшая сессия, rate-limit, недоступность сервиса
- Следовать архитектурным правилам: слои, Result-паттерн, границы модулей, DI через конструктор

**Non-Goals:**
- Остальные шаги регистрации (phone/verify, profile) — отдельные changes
- Боевой SMS-провайдер (mock-адаптер, SMS_PROVIDER=mock)
- HMAC_PHONE (открытый телефон в rate-limit — known limitation)

## Decisions

### 1. Структура Use Case

**Решение:** создать `src/app/modules/registration/use_cases/send_phone_otp.py` с классом `SendPhoneOtpUseCase`.

**Обоснование:** стандартная структура по `instructions/architecture.md` §3 (один файл = одно действие). Use Case принимает DTO (`PhoneRequest`) и возвращает `Result[RegistrationPhoneResponse, DomainError]`.

**Альтернативы:** добавить метод в существующий Use Case — нарушает принцип «один файл = одно действие».

### 2. Извлечение pre_auth из cookie

**Решение:** Router извлекает `pre_auth_id` из cookie `reg_pre_auth` и передаёт в Use Case. Use Case вызывает `PreAuthPublicApiProtocol.get_session(pre_auth_id)`.

**Обоснование:** cookie — единственный способ идентифицировать anonymous-сессию (архитектура §12). Use Case не знает про HTTP — Router извлекает cookie и передаёт как параметр.

**Альтернативы:** Use Case сам читает cookie — нарушает принцип «Use Case не знает про HTTP».

### 3. Проверка состояния pre_auth

**Решение:** Use Case проверяет `session.status == "active"` и `session.step == "email_verified"` после получения сессии. Несоответствие → `Err(FlowExpired)` или `Err(InvalidStep)`.

**Обоснование:** проверка состояния до дорогих операций (rate-limit, Keycloak, SMS) — защита от повторных запросов на неверном шаге.

**Альтернативы:** проверка после rate-limit — не защищает от DoS на Keycloak.

### 4. Rate-limit SMS-запросов на телефон

**Решение:** Use Case вызывает `RateLimitPort.check("phone", hmac_phone)` до проверки Keycloak. Превышение → `Err(RateLimitError)`.

**Обоснование:** защита от DoS на Keycloak и SMS-шлюз. Лимит 3 SMS/час на телефон (draft.md §2.3).

**Альтернативы:** rate-limit после Keycloak — не защищает от DoS на Keycloak.

### 5. Проверка занятости телефона в Keycloak

**Решение:** Use Case вызывает `KeycloakAdminPort.find_user_by_phone(phone)`. User enumeration закрыт: занятый телефон → тот же `201`, что и свободный.

**Обоснование:** проверка занятости до обновления pre_auth и отправки SMS (экономия ресурсов). User enumeration — решение Q1 из draft.md.

**Альтернативы:** проверять после отправки SMS — не закрывает user enumeration.

### 6. Обновление pre_auth и отправка SMS

**Решение:** после успешной проверки Keycloak Use Case вызывает `PreAuthPublicApiProtocol.step_session(pre_auth_id, step="phone", phone=phone)` и затем `OtpPublicApiProtocol.send_otp(pre_auth_id, channel="phone")`.

**Обоснование:** step_session — единый метод для перехода шагов state-машины (draft.md §3.2). Обновление `phone_enc` и sliding TTL выполняется внутри порта. SMS-OTP — единый сервис для email и SMS-каналов.

**Альтернативы:** дублировать логику обновления в Use Case — нарушает DRY и границы модулей.

## Risks / Trade-offs

**[Риск] Cookie может быть подменён** → **Митигация:** `pre_auth_id` — UUID v7 (непредсказуем); TTL 10 мин sliding (короткое окно атаки); проверка состояния pre_auth (status/step).

**[Риск] Rate-limit может быть обойдён через смену телефона** → **Митигация:** лимит на телефон (≤ 3 SMS/час) + лимит на IP (отдельный счётчик, вне scope этого change); в будущем — CAPTCHA (вне scope этих итераций).

**[Trade-off] HMAC_PHONE не реализован** → **Принято:** открытый телефон в rate-limit (known limitation); HMAC_EMAIL и HMAC_PHONE — отдельные changes.

**[Риск] Pre_auth может истечь до отправки SMS** → **Митигация:** TTL 10 мин sliding (достаточно для отправки); при истечении — пользователь начинает регистрацию заново (нормальное поведение).