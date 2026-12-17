# Design

## Context

Модуль `registration` — первый бизнес-модуль после фундаментальных механизмов (pre_auth, rate-limit, OTP). Архитектура слоистая: router → use_cases → public_api, с Result-паттерном для ошибок. Единственный источник правды по архитектуре — `instructions/architecture.md`.

Зависимости от других change'ов:
- Change 2.1 (`add-pre-auth-module`) — модуль `pre_auth` для создания anonymous-сессий в Valkey
- Change 2.3 (`add-rate-limit`) — порт `RateLimitPort` для проверки лимитов
- Keycloak admin API — проверка существования пользователя по email
- Keycloak email-OTP — отправка OTP через realm SMTP

## Goals / Non-Goals

**Goals:**
- Реализовать первый шаг регистрации: валидация email → rate-limit → проверка занятости → создание pre_auth → отправка email-OTP
- Закрыть user enumeration: занятый email возвращает тот же `201`, что и свободный
- Следовать архитектурным правилам: слои, Result-паттерн, границы модулей, DI через конструктор

**Non-Goals:**
- Остальные шаги регистрации (email/verify, phone, phone/verify, profile) — отдельные changes
- Интеграция с фронтендом (отдельный Vue-проект)
- Боевой SMS-провайдер (mock-адаптер, Q16)

## Decisions

### 1. Структура модуля `registration`

**Решение:** создать skeleton модуля в `src/app/modules/registration/`:
- `router.py` — FastAPI роутер с эндпоинтом `POST /registration/email`
- `schemas.py` — Pydantic-модели `EmailRequest`, `RegistrationEmailResponse`
- `errors.py` — доменные ошибки (`ValidationError`, `RateLimitError`, `ProviderUnavailableError`)
- `public_api.py` — `RegistrationPublicApiProtocol` + регистрация в `ModuleRegistry`
- `use_cases/send_email_otp.py` — Use Case с логикой сценария

**Обоснование:** стандартная структура по `instructions/architecture.md` §3 (один файл = одно действие). Skeleton позволяет subsequent changes (3.2–3.5) добавлять новые use cases без перестройки модуля.

**Альтернативы:** один файл на весь модуль — нарушает принцип «один файл = одно действие».

### 2. Интеграция с Keycloak admin API

**Решение:** Use Case вызывает `KeycloakAdminPort.find_user_by_email(email)` для проверки существования пользователя. Порт инжектится через конструктор (DI).

**Обоснование:** изоляция от конкретной реализации Keycloak-клиента (тесты с mock-адаптером). Порт уже описан в `draft.md` §3.2.

**Альтернативы:** прямой импорт Keycloak-клиента в Use Case — нарушает DI и границы модулей.

### 3. Обработка занятого email (user enumeration)

**Решение:** если email занят, Use Case логирует событие `registration_email_taken` и возвращает `Ok({"step": "email_otp_sent"})` без отправки OTP. Ответ идентичен успешному сценарию.

**Обоснование:** закрывает user enumeration (решение Q1 в `draft.md`). ИБ-аналитика видит факт занятости в логах (Loki), но клиент не получает признаков.

**Альтернативы:** возвращать `409 Conflict` — раскрывает факт регистрации email.

### 4. Rate-limit до всех операций

**Решение:** Use Case вызывает `RateLimitPort.check("email", hmac_email)` и `RateLimitPort.check("ip:flows", ip)` в начале execute(), до дорогих операций (Keycloak, Valkey).

**Обоснование:** защита от перебора до записи в Valkey и походов в Keycloak. Fail-closed при недоступности Valkey (решение Q15).

**Альтернативы:** rate-limit после проверки email — не защищает от DoS на Keycloak.

### 5. Создание pre_auth через PreAuthPublicApiProtocol

**Решение:** Use Case вызывает `PreAuthPublicApiProtocol.create_session(type="registration", email=email, ip=ip, user_agent=ua)`.

**Обоснование:** модуль `pre_auth` — единый механизм anonymous-сессий (draft.md §3.2). Прямой импорт `PreAuthRepository` запрещён (правило 2 регламента).

**Альтернативы:** дублировать логику создания pre_auth в `registration` — нарушаетDRY и границы модулей.

### 6. Отправка email-OTP через OtpPort

**Решение:** Use Case вызывает `OtpPort.send_otp(pre_auth_id, channel="email")`. Порт делегирует в Keycloak email-verify.

**Обоснование:** OTP — единый сервис для email и SMS-каналов (draft.md §3.2). Инкапсуляция логики генерации/хранения кода.

**Альтернативы:** Use Case сам генерирует код и вызывает Keycloak API — нарушает инкапсуляцию.

## Risks / Trade-offs

**[Риск] Зависимость от Keycloak** → **Митигация:** fail-closed (`503 provider_unavailable`) при недоступности; mock-адаптер для тестов.

**[Риск] Rate-limit может быть обойдён через смену IP** → **Митигация:** лимит на IP (≤ 5 pre_auth/час) + лимит на email (≤ 3 OTP/час); в будущем — CAPTCHA (вне scope этих итераций).

**[Trade-off] User enumeration закрыт, но ИБ-аналитика видит занятые email в логах** → **Принято:** это компромисс между безопасностью пользователей и потребностями ИБ-расследований (draft.md Q1).

**[Риск] Pre_auth может истечь до отправки OTP** → **Митигация:** TTL 10 мин sliding (достаточно для отправки); при истечении — пользователь начинает регистрацию заново (нормальное поведение).