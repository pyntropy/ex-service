# Design

## Context

Модуль `registration` уже создан (changes `add-registration-email`, `add-registration-email-verify`, `add-registration-phone`). Четвёртый шаг регистрации — подтверждение SMS-OTP — расширяет этот модуль новым Use Case и эндпоинтом.

Зависимости от других модулей:
- `pre_auth` — чтение сессии (`get_session`) и обновление шага (`step_session`)
- `otp` — проверка OTP-кода (`verify_otp`)
- `rate_limit` — проверка лимита попыток (`ip:otp_verify`)

## Goals / Non-Goals

**Goals:**
- Реализовать четвёртый шаг регистрации: извлечение pre_auth из cookie → проверка состояния → rate-limit → проверка OTP → обновление шага
- Обработать все сценарии ошибок: неверный код, истёкший код, исчерпан лимит, истёкшая сессия, неверный шаг
- Следовать архитектурным правилам: слои, Result-паттерн, границы модулей, DI через конструктор

**Non-Goals:**
- Остальные шаги регистрации (profile) — отдельный change
- Интеграция с фронтендом (отдельный Vue-проект)
- Боевой SMS-провайдер (mock-адаптер, Q16)

## Decisions

### 1. Структура Use Case

**Решение:** создать `src/app/modules/registration/use_cases/verify_phone_otp.py` с классом `VerifyPhoneOtpUseCase`.

**Обоснование:** стандартная структура по `instructions/architecture.md` §3 (один файл = одно действие). Use Case принимает DTO (`OtpCodeRequest`) и возвращает `Result[RegistrationPhoneVerifyResponse, DomainError]`.

**Альтернативы:** добавить метод в существующий `SendPhoneOtpUseCase` — нарушает принцип «один файл = одно действие».

### 2. Извлечение pre_auth из cookie

**Решение:** Router извлекает `pre_auth_id` из cookie `reg_pre_auth` и передаёт в Use Case. Use Case вызывает `PreAuthPublicApiProtocol.get_session(pre_auth_id)`.

**Обоснование:** cookie — единственный способ идентифицировать anonymous-сессию (архитектура §12). Use Case не знает про HTTP — Router извлекает cookie и передаёт как параметр.

**Альтернативы:** Use Case сам читает cookie — нарушает принцип «Use Case не знает про HTTP».

### 3. Проверка состояния pre_auth

**Решение:** Use Case проверяет `session.status == "active"` и `session.step == "phone"` после получения сессии. Несоответствие → `Err(FlowExpired)` или `Err(InvalidStep)`.

**Обоснование:** проверка состояния до дорогих операций (rate-limit, OTP verify) — защита от повторных запросов на неверном шаге.

**Альтернативы:** проверка после OTP verify — не защищает от DoS на OTP-порт.

### 4. Rate-limit попыток проверки кода

**Решение:** Use Case вызывает `RateLimitPort.check("ip:otp_verify", ip)` до проверки OTP. Превышение → `Err(RateLimitError)`.

**Обоснование:** защита от перебора кодов до дорогих операций (OTP verify). Лимит 10 verify/час на IP (draft.md §2.3). Счётчик уже добавлен в change `add-registration-email-verify`.

**Альтернативы:** rate-limit после OTP verify — не защищает от DoS на OTP-порт.

### 5. Проверка OTP-кода

**Решение:** Use Case вызывает `OtpPublicApiProtocol.verify_otp(pre_auth_id, channel="phone", code=code)`. Порт проверяет OTP-запись `otp:{pre_auth_id}:phone` в Valkey.

**Обоснование:** OTP — единый сервис для email и SMS-каналов (draft.md §3.2). Инкапсуляция логики генерации/хранения кода.

**Альтернативы:** Use Case сам проверяет код в Valkey — нарушает инкапсуляцию.

### 6. Обновление pre_auth при успехе

**Решение:** после успешной проверки OTP Use Case вызывает `PreAuthPublicApiProtocol.step_session(pre_auth_id, step="phone_verified")`.

**Обоснование:** step_session — единый метод для перехода шагов state-машины (draft.md §3.2). Обновление sliding TTL выполняется внутри порта.

**Альтернативы:** дублировать логику обновления в Use Case — нарушает DRY и границы модулей.

## Risks / Trade-offs

**[Риск] Cookie может быть подменён** → **Митигация:** `pre_auth_id` — UUID v7 (непредсказуем); TTL 10 мин sliding (короткое окно атаки); проверка состояния pre_auth (status/step).

**[Риск] Rate-limit может быть обойдён через смену IP** → **Митигация:** лимит на IP (≤ 10 verify/час) + лимит попыток на код (5 attempts); в будущем — CAPTCHA (вне scope этих итераций).

**[Trade-off] Проверка состояния pre_auth до rate-limit** → **Принято:** проверка состояния — дешёвая операция (чтение из Valkey), rate-limit — тоже дешёвая; порядок не критичен, но проверка состояния даёт более точные ошибки (403/409 вместо 429).

**[Риск] Pre_auth может истечь до отправки SMS** → **Митигация:** TTL 10 мин sliding (достаточно для отправки); при истечении — пользователь начинает регистрацию заново (нормальное поведение).