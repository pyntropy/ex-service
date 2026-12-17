# Регистрация и авторизация личного кабинета Ex-bank — черновик проекта

**Дата:** 2026-12-15
**Статус:** черновик (design), не ТЗ. Код не пишем — это вход для агента.
**Стек:** FastAPI (backend ex-service), Vue (отдельный фронтенд-проект), IdP — Keycloak, БД — Postgres, кеш — Valkey, логи — Loki/Grafana.
**Принцип:** документ — единственный источник правды по этой подсистеме.

## Оглавление

- [0. TL;DR](#0-tldr)
- [1. Контекст и допущения](#1-контекст-и-допущения)
  - [1.1 Домен](#11-домен)
  - [1.2 Допущения](#12-допущения)
  - [1.3 Не в scope](#13-не-в-scope)
- [2. Анонимные pre_auth-сессии: единый механизм (регистрация + вход)](#2-анонимные-pre_auth-единый-механизм-регистрация--вход)
  - [2.1 Модель pre_auth-сессии (в Valkey)](#21-модель-pre_auth-в-valkey)
  - [2.2 OTP](#22-otp)
  - [2.3 Ключи Valkey: именование, scope, key](#23-ключи-valkey-именование-scope-key)
  - [2.4 State-машины](#24-state-машины)
  - [2.5 Когда что попадает в БД](#25-когда-что-попадает-в-бд)
- [3. Архитектурное решение](#3-архитектурное-решение)
  - [3.1 Общая схема (BFF + IdP)](#31-общая-схема-bff--idp)
  - [3.2 Слои и модули](#32-слои-и-модули)
  - [3.3 Анонимный pre_auth в Valkey](#33-анонимный-pre_auth-в-valkey)
  - [3.4 Сессии, токены, Keycloak](#34-сессии-токены-keycloak)
  - [3.5 Перечень методов API](#35-перечень-методов-api)
  - [3.6 Фронтенд (контракт для Vue-проекта)](#36-фронтенд-контракт-для-vue-проекта)
- [4. Таблицы БД](#4-таблицы-бд)
  - [4.1 `users` — локальный профиль пользователя](#41-users--локальный-профиль-пользователя)
  - [4.2 `auth_sessions` — активные сессии](#42-auth_sessions--активные-сессии)
  - [4.3 `security_events` — решения защиты (append-only)](#43-security_events--решения-защиты-append-only)
  - [4.4 `outbox` — отложенная публикация событий (transactional outbox)](#44-outbox--отложенная-публикация-событий-transactional-outbox)
  - [4.5 Чего НЕ будет](#45-чего-не-будет)
- [5. Сценарии](#5-сценарии)
  - [5.1 Регистрация — полный цикл (happy path)](#51-регистрация--полный-цикл-happy-path)
  - [5.2 Регистрация — шаг 1. `POST /api/v1/registration/email`](#52-регистрация--шаг-1-post-apiv1registrationemail)
  - [5.3 Регистрация — шаг 2. `POST /api/v1/registration/email/verify`](#53-регистрация--шаг-2-post-apiv1registrationemailverify)
  - [5.4 Регистрация — шаг 3. `POST /api/v1/registration/phone`](#54-регистрация--шаг-3-post-apiv1registrationphone)
  - [5.5 Регистрация — шаг 4. `POST /api/v1/registration/phone/verify`](#55-регистрация--шаг-4-post-apiv1registrationphoneverify)
  - [5.6 Регистрация — шаг 5. `POST /api/v1/registration/profile`](#56-регистрация--шаг-5-post-apiv1registrationprofile)
  - [5.7 Регистрация — lifecycle и очистка](#57-регистрация--lifecycle-и-очистка)
  - [5.8 Вход: `POST /api/v1/authz/login`](#58-вход-post-apiv1authzlogin)
  - [5.9 Подтверждение OTP при входе: `POST /api/v1/authz/login/verify`](#59-подтверждение-otp-при-входе-post-apiv1authzloginverify)
  - [5.10 Refresh: `POST /api/v1/authz/refresh`](#510-refresh-post-apiv1authzrefresh)
  - [5.11 Fail-closed при недоступном Valkey (решение Q15)](#511-fail-closed-при-недоступном-valkey-решение-q15)
  - [5.12 Logout: `POST /api/v1/authz/logout`](#512-logout-post-apiv1authzlogout)
  - [5.13 Расследование инцидента](#513-расследование-инцидента)
  - [5.14 Блокировка пользователя по сессии (админ, токен ещё жив)](#514-блокировка-пользователя-по-сессии-админ-токен-ещё-жив)
  - [5.15 Компенсация при частичном сбое регистрации (Keycloak ≠ Postgres)](#515-компенсация-при-частичном-сбое-регистрации-keycloak--postgres)
  - [5.16 Сброс пароля / разблокировка админом](#516-сброс-пароля--разблокировка-админом)
- [6. Нефункциональные требования](#6-нефункциональные-требования)
  - [6.1 Производительность](#61-производительность)
  - [6.2 Таймауты](#62-таймауты)
  - [6.3 Фоновые задачи](#63-фоновые-задачи)
  - [6.4 Логирование и аудит](#64-логирование-и-аудит)
  - [6.5 Middleware](#65-middleware)
- [7. Вопросы информационной безопасности](#7-вопросы-информационной-безопасности)
  - [7.1 Хранение OTP-кодов](#71-хранение-otp-кодов)
  - [7.2 Заброс ботами и перебор паролей (главный риск)](#72-заброс-ботами-и-перебор-паролей-главный-риск)
  - [7.3 Потеря анонимного состояния (Valkey restart/flush)](#73-потеря-анонимного-состояния-valkey-restartflush)
  - [7.4 ПДн в кеше](#74-пдн-в-кеше)
  - [7.5 User enumeration (закрыт — решение Q1)](#75-user-enumeration-закрыт--решение-q1)
  - [7.6 Слабые пароли](#76-слабые-пароли)
  - [7.7 XSS и хранение токенов](#77-xss-и-хранение-токенов)
  - [7.8 Перехват токенов (MITM)](#78-перехват-токенов-mitm)
  - [7.9 Session fixation / подмена pre_auth](#79-session-fixation--подмена-pre_auth)
  - [7.10 Аудит и расследования](#710-аудит-и-расследования)
  - [7.11 Keycloak как единая точка отказа](#711-keycloak-как-единая-точка-отказа)
  - [7.12 Распределённая транзакция (Keycloak + Postgres)](#712-распределённая-транзакция-keycloak--postgres)
- [8. Принятые решения (по ответам на вопросы)](#8-принятые-решения-по-ответам-на-вопросы)
- [9. Идеи для ИБ (вне MVP)](#9-идеи-для-иб-вне-mvp)
- [10. ТЗ для агента](#10-тз-для-агента)
  - [10.1 Реализовать](#101-реализовать)
  - [10.2 Не реализовывать в этой итерации](#102-не-реализовывать-в-этой-итерации)
  - [10.3 Критерии приёмки](#103-критерии-приёмки)
  - [10.4 Зависимости](#104-зависимости)
- [11. Следующие шаги](#11-следующие-шаги)

---

## 0. TL;DR

- **Анонимное состояние — только в кеше (Valkey).** И регистрация, и вход — ephemeral pre_auth-машина в кеше: состояние шагов, OTP-хеши, счётчики попыток, IP-блоки. Всё живёт по TTL. **В БД на публичных ручках не пишется ничего** — перебор паролей или боты не могут нагрузить Postgres.
- **В БД пишем только два типа записей:**
  1. **Успех:** регистрация → `users` + `auth_sessions`; вход → `auth_sessions`.
  2. **Решения защиты:** `security_events` — `ip_blocked`, `account_locked`, `account_unlocked`, risk-alert. Асинхронно и **только по триггеру** (сработал порог / блокировка / разблокировка), а не на каждый инцидент.
- **Сырые события (каждая попытка, каждый отказ) — в структурные логи (Loki), не в БД.** Дёшево, ищется в Grafana, не блокирует запрос.
- **Вход — всегда с OTP** (решение): пароль → OTP → сессия. Один канал — SMS.
- **Регистрация и вход — одна страница на фронте** (`/registration`, `/login`), переиспользуют OTP-компоненты. На бэкенде — два неймспейса, но общий механизм anonymous pre_auth в кеше (`type: registration | login`).
- **Учётки и пароли — только в Keycloak.** ex-service держит локальный профиль `users` (зеркало IdP, создаётся при регистрации).
- **Email-OTP отправляет Keycloak** (свой realm SMTP), телефонный — SMS-шлюз ex-service.
- **Сессии Keycloak ↔ `auth_sessions` связываются через `sid`** — один источник истины по активным сессиям, `auth_sessions` — журнал и UI.
- **Админ-разблокировка** — ручка из Swagger (без UI): снять блокировку IP и учётки.
- Вопросы ИБ — раздел 7, принятые решения — раздел 8, идеи для ИБ — раздел 9, ТЗ для агента — раздел 10.

---

## 1. Контекст и допущения

### 1.1 Домен

- Клиенты кабинета — **юрлица и ИП** (физлица банк не обслуживает). Физлицо в системе — representative/подписант юрлица.
- Регистрация — вход **представителя юрлица/ИП**: подтверждение email → подтверждение телефона → ФИО + пароль → авторизованная зона.
- Анкета юрлица верифицируется банком вручную (вне этого черновика). До верификации статус `pending_verification`.

### 1.2 Допущения

| # | Допущение | Почему так |
|---|-----------|------------|
| A1 | Учётки создаёт ex-service программно через admin API Keycloak (service-account confidential-клиент) | Контроль жизненного цикла, OTP-гейтинг на своей стороне, единый аудит |
| A2 | Пароль хранит только Keycloak; ex-service пароли не хранит и не логирует | Разделение ответственности, меньшая поверхность атаки |
| A3 | Пароль с 5-го шага передаётся один раз: валидация → сразу создание пользователя и credentials в Keycloak | Не гоняем секрет через несколько сервисов |
| A4 | **Анонимное состояние (регистрация и вход) живёт только в Valkey, не в БД** | Публичные ручки под перебором/ботами не должны трогать Postgres; TTL сам чистит |
| A5 | В БД пишем только успехи и решения защиты (асинхронно, по триггеру) | БД — для персистентных артефактов, не для потока инцидентов |
| A6 | Сырые события (все попытки/отказы) — в структурные логи (Loki), не в БД | Дёшево, не блокирует, расследование через Grafana/LogQL |
| A7 | ex-service — BFF: Vue не общается с Keycloak напрямую | Keycloak закрыт извне, единый аудит и формат ошибок |
| A8 | Valkey — только ephemeral-состояние и rate-limit; потеря незавершённого pre_auth при рестарте приемлема | Простота; пользователь начинает заново |
| A9 | Регистрация завершается без верификации банком, статус `pending_verification` | Верификация анкеты — отдельный ручной процесс |
| A10 | **Вход всегда с OTP (SMS)** | Решение Q5; единый предсказуемый UX, выше стойкость к утечке паролей |
| A11 | **Email-OTP — Keycloak (realm SMTP), SMS-OTP — шлюз ex-service** | Решение Q3; Keycloak умеет email-OTP из коробки, SMS — вне его зоны |

### 1.3 Не в scope

- Верификация анкеты сотрудником банка.
- Управление пользователями организации (приглашения, роли, доверенности).
- Смена пароля / восстановление пароля.
- Прямой Keycloak flow на фронтенде.
- MFA/2FA как отдельная система (OTP при входе — в scope, см. раздел 5).
- UI админ-ручек (сначала Swagger, см. Q7-решение).

---

## 2. Анонимные pre_auth-сессии: единый механизм (регистрация + вход)

И регистрация, и вход — это **anonymous pre_auth**: многошаговая state-машина под unidentified-пользователем. Механизм общий, типы разные.

### 2.1 Модель pre_auth-сессии (в Valkey)

Один pre_auth = одна запись в кеше (hash):

```
pre_auth:{pre_auth_id}                          hash, TTL 30 мин sliding
```

| Поле | Тип | Обязательное | Описание |
|------|-----|--------------|----------|
| `type` | string | Да | Тип pre_auth: `registration` или `login`. Определяет state-машину |
| `step` | string | Да | Текущий шаг state-машины. Registration: `email`, `email_verified`, `phone`, `phone_verified`. Login: `otp_pending`. После завершения — `completed` |
| `status` | string | Да | `active` (в процессе), `completed` (успех), `failed` (ошибка). pre_auth с `status != active` не принимает новые шаги |
| `email_enc` | string | Нет (registration) | Зашифрованный email (Fernet, ключ из env). Нужен для resend и отправки. Затирается после `completed` |
| `phone_enc` | string | Нет (registration) | Зашифрованный телефон. Аналогично email |
| `email_verified` | bool | Нет (registration) | `true` после успешной проверки email-OTP |
| `phone_verified` | bool | Нет (registration) | `true` после успешной проверки SMS-OTP |
| `login_hash` | string | Нет (login) | HMAC-SHA256 от логина (email/телефон). Нужен для account-rate-limit (`rl:acct:{HMAC_LOGIN}`). Без самого логина — только хеш |
| `keycloak_sid` | string | Нет (login) | `sid` из claims Keycloak-сессии. Заполняется после успешного password grant (до OTP). Сохраняется в `auth_sessions.keycloak_sid` при создании сессии |
| `ip` | string | Да | IP клиента при создании pre_auth. Для аудита и rate-limit |
| `user_agent` | string | Да | User-Agent клиента. Для аудита |
| `created_at` | timestamp | Да | Когда создан pre_auth |
| `updated_at` | timestamp | Да | Когда последний раз обновлялся (sliding TTL) |

**TTL:** 30 минут, **sliding** — `EXPIRE` обновляется на каждое действие (шаг, OTP-проверка). Если 30 минут нет активности — ключ исчезает из Valkey, pre_auth считается истёкшим.

**Ключ `pre_auth:{pre_auth_id}`:**
- `{pre_auth_id}` — UUID v7, генерируется сервером при создании pre_auth.
- Уходит клиенту в HttpOnly cookie: `reg_pre_auth` (регистрация) или `login_pre_auth` (вход).
- Сервер по cookie находит запись в кеше и проверяет `step` / `status`.

**Две cookie:** `reg_pre_auth` и `login_pre_auth` — чтобы регистрация и вход в разных вкладках не перетёрли друг друга (у каждого pre_auth свой `pre_auth_id`).

### 2.2 OTP

**Email-канал (регистрация):** отправляет **Keycloak** — realm с настроенным SMTP, встроенный email-OTP (Action → Verify Email / Execute Actions). ex-service создаёт pre_auth и дёргает Keycloak-провайдер. Плюс: Keycloak сам хранит состояние проверки, стандартный механизм, минимум своего кода.

**Телефонный канал (регистрация) и вход:** **SMS-шлюз ex-service** (Keycloak SMS не умеет). OTP генерирует ex-service, хранит хеш в Valkey (ниже), отправляет через SMS-провайдера (Q16 — решено: mock-адаптер сейчас, боевой провайдер позже).

```
otp:{pre_auth_id}:{channel}                 hash, TTL 5 мин
```

| Поле | Тип | Обязательное | Описание |
|------|-----|--------------|----------|
| `code_hash` | string | Да | **argon2id** от 6-значного кода. Slow hash — короткий код (10^6 вариантов) устойчив к перебору только при ограничении attempts. Голый SHA-256 не годится |
| `attempts` | int | Да | Счётчик неудачных проверок. Увеличивается при каждом провале. `max_attempts` (5) — лимит |
| `max_attempts` | int | Да | Лимит попыток. По умолчанию 5. После исчерпания код «мёртв», нужен resend |
| `sent_at` | timestamp | Да | Когда код был отправлен. Для аудита |
| `expires_at` | timestamp | Да | `sent_at + 5 мин`. Жёсткий TTL (не sliding) |

**TTL ключа:** 5 минут (жёсткий, не sliding). После истечения ключ исчезает из Valkey — код больше не проверяется.

**Ключ `otp:{pre_auth_id}:{channel}`:**
- `{pre_auth_id}` — тот же UUID v7, что и у pre_auth. OTP привязан к конкретному pre_auth.
- `{channel}` — `email` или `phone`. Один pre_auth может иметь два канала (email + phone) — два независимых OTP.

**Resend (повторная отправка):** перезаписывает ту же запись — новый `code_hash`, `attempts = 0`, новый `sent_at` / `expires_at`, новый TTL. Старый код становится недействительным.

**Проверка:** argon2 verify (constant-time по построению). Провал → `attempts++`, лог в Loki. Успех → ключ удаляется из Valkey (код больше не нужен).

**ПДн в pre_auth:** email/телефон хранятся **зашифрованными на приложении** (Fernet, ключ из env). Valkey только во внутренней сети с AUTH, без RDB/AOF-дампа для этих ключей. В логах и БД — только HMAC-хеши.

### 2.3 Ключи Valkey: именование, scope, key

Все ключи строятся по схеме `prefix:scope:identifier`. Ниже — полный справочник с расшифровкой каждого компонента.

**Обозначения:**
- `HMAC_EMAIL(x)` — HMAC-SHA256 от нормализованного email (lowercase, trim) с секретным ключом из env. Низкая энтропия email делает голый SHA-256 переборным словарём — поэтому HMAC.
- `HMAC_PHONE(x)` — HMAC-SHA256 от нормализованного телефона (E.164, без разделителей).
- `HMAC_LOGIN(x)` — HMAC-SHA256 от нормализованного логина (email или телефон, lowercase).
- `IP` — реальный IP клиента (из `X-Forwarded-For` за прокси / напрямую, в зависимости от деплоя). Нормализуется до строки.

#### pre_auth (состояние регистрации/входа)

```
pre_auth:{pre_auth_id}                          hash, TTL 30 мин sliding
```

| Компонент | Что это | Откуда берётся |
|-----------|---------|----------------|
| `pre_auth` | Префикс — тип сущности | Константа в коде |
| `{pre_auth_id}` | UUID v7, серверный идентификатор pre_auth | Генерируется при создании pre_auth (шаг 1 регистрации / шаг 1 входа). Уходит клиенту в HttpOnly cookie (`reg_pre_auth` / `login_pre_auth`). По cookie сервер находит нужную запись |

**Как «узнаём, что это тот же пользователь»:** pre_auth привязан к cookie. Один браузер → один `pre_auth_id` → одна запись в кеше. Если пользователь открыл новую вкладку — новый `pre_auth_id`, новый pre_auth (независимые регистрации/входы не мешают друг другу).

#### OTP (вызовы одноразовых кодов)

```
otp:{pre_auth_id}:{channel}                 hash, TTL 5 мин
```

| Компонент | Что это | Откуда берётся |
|-----------|---------|----------------|
| `otp` | Префикс | Константа |
| `{pre_auth_id}` | UUID v7 pre_auth | Тот же, что у pre_auth — OTP привязан к конкретному pre_auth |
| `{channel}` | `email` или `phone` | Константа в коде: на шаге email → `email`, на шаге phone → `phone` |

**Зачем `pre_auth_id` в ключе:** один pre_auth может иметь два канала (email и phone) — два независимых OTP. Ключ `otp:{pre_auth_id}:email` и `otp:{pre_auth_id}:phone` не пересекаются.

#### Rate-limit счётчики

```
rl:{operation}:{identifier}     счётчик (INCR), TTL = окно сброса
```

**Schema ключа:** `rl:{operation}:{identifier}` — где `{operation}` определяет **что** считаем, `{identifier}` — **кого** (IP, учётка, email, телефон).

| Operation | Identifier | Что считаем | Окно | Порог | Когда используется |
|-----------|-----------|-------------|------|-------|--------------------|
| `ip:flows` | `IP` | Созданий pre_auth с одного IP | 1 час | 5 | Шаги 1, 3 регистрации, шаг 1 входа — перед созданием pre_auth |
| `ip:otp` | `IP` | OTP-запросов с одного IP | 1 час | 3 | Шаги 1, 3 регистрации, шаг 1 входа — перед отправкой OTP |
| `ip:logins` | `IP` | Попыток входа (password grant) с одного IP | 1 мин | 5 | Шаг 1 входа — перед password grant |
| `acct` | `HMAC_LOGIN(login)` | Неудачных логинов на одну учётку | 1 час | 10 | Шаг 1 входа — после провала password grant |
| `email` | `HMAC_EMAIL(email)` | Email-OTP запросов на один email | 1 час | 3 | Шаг 1 регистрации — перед отправкой email-OTP |
| `phone` | `HMAC_PHONE(phone)` | Phone-OTP запросов на один телефон | 1 час | 3 | Шаг 3 регистрации — перед отправкой SMS-OTP |

**Почему `operation` — это составная часть ключа, а не отдельный scope:**
- Разные операции имеют **разные пороги и окна** (5 pre_auth/час, 3 OTP/час, 5 логинов/мин).
- Один и тот же IP может одновременно: создавать pre_auth (лимит 5/час), отправлять OTP (лимит 3/час), пытаться войти (лимит 5/мин).
- Если бы ключ был `rl:ip:{IP}` — все три счётчика конфликтуют (один ключ, три порога).
- Поэтому `operation` включает и тип, и объект: `ip:flows`, `ip:otp`, `ip:logins` — три независимых счётчика для одного IP.

**Примеры ключей в runtime:**
```
rl:ip:flows:1.2.3.4             → счётчик созданий pre_auth с IP 1.2.3.4 за час (порог 5)
rl:ip:otp:1.2.3.4               → счётчик OTP-запросов с IP 1.2.3.4 за час (порог 3)
rl:ip:logins:1.2.3.4            → счётчик попыток входа с IP 1.2.3.4 за минуту (порог 5)
rl:acct:a1b2c3d4...             → счётчик неудачных логинов для учётки с HMAC a1b2c3d4... за час (порог 10)
rl:email:e5f6a7b8...            → счётчик email-OTP запросов на email с HMAC e5f6a7b8... за час (порог 3)
rl:phone:c9d0e1f2...            → счётчик phone-OTP запросов на телефон с HMAC c9d0e1f2... за час (порог 3)
```

**Каждый ключ — независимый счётчик** со своим TTL (окном сброса) и порогом. При превышении порога → `429 rate_limited`.

**Как «узнаём, что это тот же пользователь»:**
- **По IP:** IP comes from `X-Forwarded-For` (или direkt из соединения). Один и тот же IP → один и тот же ключ → счётчик накапливается.
- **По учётке:** `HMAC_LOGIN(login)` — детерминистичен: один и тот же email/телефон → один и тот же HMAC → один и тот же ключ. Это и есть «тот же пользователь» для account-rate-limit.
- **По email/телефону:** аналогично — `HMAC_EMAIL` / `HMAC_PHONE` детерминистичны.

#### Блокировки

```
block:ip:{IP}                  строка (значение = причина), TTL = длительность блока (15–60 мин)
block:acct:{HMAC_LOGIN}        строка (значение = причина), TTL = длительность блока
```

| Компонент | Что это | Откуда берётся |
|-----------|---------|----------------|
| `block` | Префикс | Константа |
| `ip` / `acct` | Scope | Какой объект блокируем |
| `{IP}` / `{HMAC_LOGIN}` | Идентификатор | IP клиента / HMAC логина |

**Middleware:** перед любым публичным запросом проверяет `block:ip:{IP}` → если ключ существует, отдаёт `429 rate_limited`.

**Админ-разблокировка:** `POST /api/v1/admin/unblock` с параметром `{ "type": "ip" | "account", "identifier": "..." }` → удаляет `block:ip:{IP}` или `block:acct:{HMAC_LOGIN}` из Valkey + пишет `ip_unblocked` / `account_unlocked` в `security_events`.

#### Сводная таблица ключей

| Ключ | Тип | TTL | Назначение |
|------|-----|-----|------------|
| `pre_auth:{pre_auth_id}` | hash | 30 мин sliding | Состояние регистрации/входа |
| `otp:{pre_auth_id}:email` | hash | 5 мин | Email-OTP (hash кода, attempts) |
| `otp:{pre_auth_id}:phone` | hash | 5 мин | Phone-OTP |
| `rl:ip:flows:{IP}` | counter | 1 час | Лимит созданий pre_auth с IP (порог 5) |
| `rl:ip:otp:{IP}` | counter | 1 час | Лимит OTP-запросов с IP (порог 3) |
| `rl:ip:logins:{IP}` | counter | 1 мин | Лимит попыток входа с IP (порог 5) |
| `rl:acct:{HMAC_LOGIN}` | counter | 1 час | Лимит неудачных логинов на учётку (порог 10) |
| `rl:email:{HMAC_EMAIL}` | counter | 1 час | Лимит email-OTP на email (порог 3) |
| `rl:phone:{HMAC_PHONE}` | counter | 1 час | Лимит phone-OTP на телефон (порог 3) |
| `block:ip:{IP}` | string | 15–60 мин | Блокировка IP |
| `block:acct:{HMAC_LOGIN}` | string | 15–60 мин | Блокировка учётки |

**Schema:** `rl:{operation}:{identifier}` — где `{operation}` может быть составным (`ip:flows`, `ip:otp`, `ip:logins`) или простым (`acct`, `email`, `phone`). Это позволяет иметь несколько независимых счётчиков для одного IP с разными порогами и окнами.

- **Rate-limit проверяется ДО любой записи и до дорогих операций** (создание pre_auth, отправка OTP, password grant).
- Middleware проверяет `block:ip:{IP}` перед любой публичной ручкой → заблокированный IP получает `429`.
- **Valkey недоступен → public-эндпоинты отдают `503` (fail-closed).** Для банка лучше временно отказать, чем разрешить неограниченный перебор. Сценарий — раздел 5.11.

### 2.4 State-машины

**Registration:**
```
email ──OTP ok──> email_verified ──phone──> phone ──OTP ok──> phone_verified ──profile──> completed
```

**Login (OTP обязателен — решение Q5):**
```
password ──OK──> otp_pending ──SMS OTP ok──> completed (сессия создаётся)
password ──fail──> (счётчик неудач, лог)
```

### 2.5 Когда что попадает в БД

| Событие | В БД? | Куда |
|---------|-------|------|
| Создание pre_auth, каждый шаг, OTP-sent/verified/failed | **Нет** — только логи (Loki) + Valkey | — |
| Rate-limit сработал (но блокировки нет) | Нет — логи | — |
| **Успешная регистрация** | Да | `users` + `auth_sessions` (+ audit-событие) |
| **Успешный вход** | Да | `auth_sessions` (+ audit-событие) |
| **Решение защиты: ip_blocked / account_locked / account_unlocked / risk_alert** | Да, асинхронно | `security_events` |
| Logout / revoke сессии | Да | статус в `auth_sessions` (+ audit) |

**Принцип:** поток инцидентов не троает Postgres; в БД попадают только персистентные артефакты — успехи и вердикты защиты. Вердикт пишется **асинхронно** (через очередь/event bus), никогда синхронно в request-path публичной ручки.

---

## 3. Архитектурное решение

### 3.1 Общая схема (BFF + IdP)

```
[Vue SPA] ──HTTPS──> [ex-service (BFF)] ──внутренняя сеть──> [Keycloak (IdP)]
                          │                                      │
                          ├── Postgres (users, auth_sessions, security_events)
                          ├── Valkey (pre_auth, OTP, rate-limit, IP-блоки)
                          └── Loki (структурные логи)
```

- Vue не общается с Keycloak напрямую. Все auth/registration-эндпоинты у ex-service; Keycloak по внутренней сети, из интернета недоступен.
- ex-service — BFF: единая точка входа, формат ошибок, аудит, контроль сессий.

### 3.2 Слои и модули

- **Модуль `pre_auth` (модуль-механизм):** единый механизм anonymous-сессий (Valkey): создание/шаги/завершение, cookie `reg_pre_auth`/`login_pre_auth`, state-машины registration/login. Порт `PreAuthPort`, public API `PreAuthPublicApiProtocol` — другие модули (registration, authz) зависят от протокола, не от реализации.
  - **Что это за модуль:** механический, не бизнесовый — как `audit/` (тоже не бизнес-домен, а инфраструктура аудита). Отличие от `audit`: данные ephemeral, живут только в Valkey по TTL, в БД ничего не пишется (A4/A8).
  - **Потребители:** `registration`, `authz` — только через `PreAuthPublicApiProtocol`, прямой импорт запрещён (правило 2 регламента).
  - **Границы:** не содержит доменных правил регистрации/входа (проверка email, валидация пароля, создание пользователя в Keycloak) — только контейнер состояния и переходы шагов. Доменная логика — в модулях-потребителях.
  - **State-машины:** `registration`: `email → email_verified → phone → phone_verified → completed`; `login`: `otp_pending → completed`. Переходы шагов — техническая механика, не домен.
- **Модуль `registration`:** 5 use case'ов (email, email/verify, phone, phone/verify, profile). Email-OTP через Keycloak, SMS-OTP через шлюз.
- **Модуль `authz`:** login (пароль → **всегда SMS-OTP**), login/verify, refresh, logout, rate-limit.
- **OTP-сервис:** генерация (SMS-канал), argon2id-хеш, лимиты попыток, resend, отправка (async). Email-канал — через Keycloak.
- **Rate-limit + IP-блоки:** Valkey-счётчики до дорогих операций; middleware проверки блока; fail-closed (сценарий 5.11).
- **Интеграция Keycloak:** admin-адаптер (создание пользователя, credentials, атрибуты, поиск по email/телефон), email-OTP провайдер, password/refresh grant, revocation, закрытие сессии по `sid`. Боевой + mock.
- **Порты:** `PreAuthPort`, `KeycloakAdminPort`, `OtpPort`, `RateLimitPort`, `SmsPort` (+ mock-адаптеры).
- **События/аудит:** `UserRegisteredEvent`, `LoginSucceededEvent`, `LoginFailedEvent`, security-вердикты.

### 3.3 Анонимный pre_auth в Valkey

Единый механизм для регистрации и входа — см. раздел 2 (Модель pre_auth-сессии, OTP, ключи Valkey, state-машины). Отличия типов:

- **Registration:** state-машина `email → email_verified → phone → phone_verified → completed`; два канала OTP (email + phone); cookie `reg_pre_auth`.
- **Login:** state-машина `otp_pending → completed`; один канал (SMS); cookie `login_pre_auth`; в pre_auth хранится `login_hash` и `keycloak_sid`.

### 3.4 Сессии, токены, Keycloak

#### 3.4.1 Модель

| Компонент | Хранение | TTL | Назначение |
|-----------|----------|-----|------------|
| Анонимный pre_auth (регистрация/вход) | Valkey | 30 мин sliding / OTP 5 мин | State-машина, OTP, счётчики |
| IP-блоки и rate-limit | Valkey | минуты/часы | Анти-бот |
| Активная сессия | Postgres `auth_sessions` | 30 мин неактивности / 24 ч абсолютных | Журнал, контроль, revoke, UI «мои устройства» |
| Access-токен (JWT) | Keycloak, фронтенд в памяти | 5 мин | API-доступ |
| Refresh-токен | Keycloak, фронтенд в HttpOnly cookie | 30 дней, ротация | Обновление access |
| Сессия Keycloak | Keycloak (UserSession) | realm SSO | Факт existence IdP-сессии, `sid` |

#### 3.4.2 Почему гибрид JWT + серверная сессия

- **Только JWT:** нельзя принудительно разлогинить, нет списка сессий, нет журнала входов.
- **Только серверная сессия:** каждый межсервисный запрос требует похода в БД; нет стандартного токен-механизма.
- **Гибрид:** JWT для API и межсервисного обмена, серверная сессия — журнал, контроль, revoke.

#### 3.4.3 BFF-паттерн

Vue не общается с Keycloak напрямую. Все auth/registration-эндпоинты у ex-service; Keycloak по внутренней сети, из интернета недоступен.

#### 3.4.4 Проверка JWT в ex-service

- `core/security.py`: `Depends(get_current_user)` — подпись, `exp`, `aud`, `iss`; извлечение `sub` (keycloak_user_id), `sid` (keycloak_sid).
- Дополнительно: сессия активна в `auth_sessions` (не revoked/expired) — покрывает «токен валиден, но пользователь разлогинен».

#### 3.4.5 Синхронизация сессий Keycloak ↔ `auth_sessions` (решение Q10/Q14)

**Проблема:** у Keycloak есть свои сессии (UserSession, SSO) и свои таймауты (SSO Max Dissatisfaction, Offline Session). Наша `auth_sessions` — отдельная. Как не разъехаться?

**Решение — один источник истины + связка через `sid`:**

1. **Источником истины по активным сессиям является Keycloak** (он выдаёт токены и знает про UserSession). Наша `auth_sessions` — **журнал и UI-слой** (список «мои устройства/сессии», история входов, revoke).
2. **Связка:** при успешном OTP-входе ex-service сохраняет `keycloak_sid` (из claims токена) в `auth_sessions`. `sid` — UNIQUE. Это якорь: по нему находим нашу сессию по Keycloak-сессии и наоборот.
3. **Revoke (logout):** ex-service ставит `auth_sessions.status = revoked` + отзывает refresh-токен + закрывает Keycloak-сессии по `sid` (admin API: `DELETE /admin/realms/{realm}/sessions/{sid}` или logout всех сессий пользователя). Обе системы сходятся.
4. **Таймауты:**
   - **Access/refresh — в Keycloak** (realm settings: SSO Session Idle/Max, Refresh Token Rotation). Это управление жизненным циклом токенов.
   - **Неактивность/жизнь `auth_sessions` — в ex-service** (30 мин неактивности / 24 ч абсолютных). Это журнал и контроль «активна ли сессия» при каждом запросе.
   - **Не дублируем:** Keycloak не лезет в нашу таблицу, ex-service не управляет Keycloak-сессиями кроме revoke по `sid`.
5. **Истечение:** job ex-service закрывает свои `auth_sessions` по таймауту; Keycloak-сессия истекает по своим realm-таймаутам независимо. Расхождение «наша закрыта, KC ещё жива» — не проблема: токен Keycloak отозван на refresh, а `auth_sessions.revoked` блокирует API.
6. **Настройки Keycloak зафиксировать в realm** (см. раздел 8): SSO Session Idle = 30 мин, SSO Session Max = 24 ч, Refresh Token Rotation = On. Эти значения — источник правды для токенов; наши `auth_sessions`-таймауты подстраиваются под них.

#### 3.4.6 Хранение токенов и сессий на фронтенде

**Что хранит фронтенд:**
- **Access-токен** — **только в памяти JS** (не localStorage, не sessionStorage: XSS их прочитает). При перезагрузке страницы — запрос `/authz/refresh` для восстановления.
- **Refresh-токен** — HttpOnly cookie (Secure, SameSite=Strict, Path=/api/v1/authz). XSS не может прочесть HttpOnly cookie.
- **`session_id`** — HttpOnly cookie (Secure, SameSite=Strict). Это идентификатор сессии в `auth_sessions` (Postgres). Фронтенд **не хранит** `session_id` в JS — он живёт только в cookie и отправляется сервером при каждом запросе.

**Как сервер связывает запрос с сессией:**
1. Фронтенд отправляет запрос с cookie `session_id` + `Authorization: Bearer <access_token>`.
2. Сервер извлекает `session_id` из cookie, ищет в `auth_sessions` (Postgres).
3. Проверяет: `status = active`, `expires_at > now()`, `last_activity_at + 30 мин > now()`.
4. Если сессия найдена и активна — запрос пропускается, `last_activity_at` обновляется (не чаще раза в N минут).
5. Если сессия не найдена / истекла / revoked — `401 session_expired` или `401 session_revoked`.

**Блокировка пользователя по сессии (удалить у себя, токен ещё жив):**
- **Сценарий:** админ/ИБ решает заблокировать пользователя. Токен Keycloak ещё валиден (5 мин), но доступ надо cut.
- **Решение:** `UPDATE auth_sessions SET status = 'revoked', ended_at = now() WHERE id = <session_id>`.
- **Эффект:** при следующем запросе сервер не найдёт активную сессию → `401`. Фронтенд получит `401` и сделает logout (очистит cookie).
- **Токен Keycloak** останется валиден ещё до 5 минут, но **наши API его не пустят** — проверка сессии в `auth_sessions` блокирует доступ.
- **Дополнительно (опционально):** можно отозвать refresh-токен в Keycloak (revocation endpoint) и закрыть Keycloak-сессию по `sid` — тогда даже refresh не сработает. Но для «сразу cut доступ» достаточно `auth_sessions.status = revoked`.

**CSRF-защита:** refresh/logout защищены SameSite=Strict cookie + при необходимости double-submit token.

**CSP-заголовки** на Vue-фронтенде — обязательно (XSS-защита).

#### 3.4.7 Расследования: что и где смотрим (решение Q14)

| Вопрос ИБ | Где смотреть |
|-----------|--------------|
| Все попытки входа (успех/отказ), IP, UA | **Loki** (логи `authz_login_*`) |
| Вердикты защиты (блокировки IP/учётки) | **`security_events`** (Postgres) |
| Итоги: кто вошёл, с каких устройств, активные сессии | **`auth_sessions`** (Postgres) |
| Существование IdP-сессии, её `sid`, токены | **Keycloak Admin** (UserSession) + логи |
| Регистрация: шаги, OTP, отказы | **Loki** (pre_auth-события) + **Keycloak** (создание пользователя) |
| Пароль/credentials | **Только Keycloak** (хеш), в ex-service/логах нет |

**Сценарий «расследуем инцидент»:** Loki (что происходило, таймлайн) → `security_events` (какие блокировки сработали) → `auth_sessions` (какие сессии созданы/отозваны) → Keycloak Admin (UserSession по `sid`, история аутентификаций).

### 3.5 Перечень методов API

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/api/v1/registration/email` | Запрос email-OTP, создание pre_auth |
| POST | `/api/v1/registration/email/verify` | Подтверждение email OTP |
| POST | `/api/v1/registration/phone` | Запрос SMS-OTP на телефон |
| POST | `/api/v1/registration/phone/verify` | Подтверждение телефон OTP |
| POST | `/api/v1/registration/profile` | ФИО + пароль, создание учётки, токены |
| POST | `/api/v1/authz/login` | Вход: пароль → SMS-OTP (всегда) |
| POST | `/api/v1/authz/login/verify` | Подтверждение SMS-OTP при входе |
| POST | `/api/v1/authz/refresh` | Обновление токенов (ротация) |
| POST | `/api/v1/authz/logout` | Выход, revoke сессии |
| POST | `/api/v1/admin/unblock` | **Админ:** разблокировка IP / учётки (Swagger, без UI) |

Детальные спечи — по шаблону `docs/templates/api.md`, файлы в `docs/API/registration/` и `docs/API/authz/`.

### 3.6 Фронтенд (контракт для Vue-проекта)

- `/registration` и `/login` — на одной странице/разделе, переиспользуют компоненты OTP-шага.
- Регистрация: 5 шагов, cookie `reg_pre_auth`.
- Вход: 2 шага (пароль → SMS-OTP, **всегда**), cookie `login_pre_auth`.
- Токены: access в памяти, refresh в HttpOnly cookie.
- Все ошибки — формат `{"error": {"code", "message", "request_id"}}`; UI мапит `code` на сообщения.
- UI-детали (верстка, таймеры OTP, resend) — в отдельном Vue-проекте, здесь только контракты.

---

## 4. Таблицы БД

В БД — только персистентные артефакты: успехи и решения защиты. Миграции Alembic, идентификаторы — UUID v7.

### 4.1 `users` — локальный профиль пользователя

Зеркало учётки Keycloak: FK-цель для сессий/заявок/документов, статусы и верификация на стороне банка. Учётка и пароль — только в Keycloak. Профиль создаётся при регистрации (шаг 5); рассинхрон «есть в KC, нет в БД» — инцидент данных (лог + ИБ-алерт), см. Q13.

| Колонка | Тип | Nullable | Описание |
|---------|-----|----------|----------|
| id | uuid | Нет | PK, UUID v7 |
| keycloak_user_id | uuid | Нет | Id-пользователя в Keycloak. UNIQUE |
| last_name | text | Нет | Фамилия (ПДн — маскирование в логах) |
| first_name | text | Нет | Имя (ПДн) |
| middle_name | text | **Да** | Отчество — **необязательное** |
| email | text | Нет | Email (логин). UNIQUE |
| phone | text | Да | Телефон, E.164 |
| status | user_status | Нет | default `pending_verification` |
| created_at | timestamptz | Нет | |
| updated_at | timestamptz | Нет | |

**`user_status`:** `pending_verification` (анкета не верифицирована), `active` (верифицирован), `blocked` (заблокирован), `deleted` (soft-delete).

**Индексы:** UNIQUE `keycloak_user_id`; UNIQUE `email`; `(status)`.

### 4.2 `auth_sessions` — активные сессии

Создаётся **только после успешного входа (пароль + OTP) или завершённой регистрации**. Анонимных строк нет.

| Колонка | Тип | Nullable | Описание |
|---------|-----|----------|----------|
| id | uuid | Нет | PK, UUID v7. Идентификатор сессии — cookie `session_id` |
| user_id | uuid | Нет | FK → `users.id` |
| keycloak_sid | uuid | Нет | `sid` Keycloak-сессии (claim в токенах). Связь с IdP-сессией. UNIQUE |
| created_at | timestamptz | Нет | |
| last_activity_at | timestamptz | Нет | Обновляется не чаще раза в N минут |
| expires_at | timestamptz | Нет | Абсолютный лимит жизни (24 ч) |
| ended_at | timestamptz | Да | Завершение: logout, revoke, истечение |
| status | auth_session_status | Нет | default `active` |
| device_info | jsonb | Нет | `user_agent`, `ip_address`, `os`, `browser`, `device_type` |

**`auth_session_status`:** `active`, `expired` (таймаут), `revoked` (logout/смена пароля/блокировка/админ).

**Индексы:** `(user_id, status)`; `(status, expires_at)`; UNIQUE `keycloak_sid`.

**Lifecycle:** создаётся при входе/регистрации; закрывается при logout/revoke/истечении; **не удаляется — журнал**.

### 4.3 `security_events` — решения защиты (append-only)

Сюда попадают **только вердикты защиты**, а не поток инцидентов. Пишется **асинхронно** (event bus / очередь), никогда синхронно в request-path. Write-only: UPDATE/DELETE запрещены.

| Колонка | Тип | Nullable | Описание |
|---------|-----|----------|----------|
| id | uuid | Нет | PK, UUID v7 |
| created_at | timestamptz | Нет | |
| event_type | security_event_type | Нет | Тип вердикта (см. ниже) |
| subject_type | subject_type | Нет | `ip` / `account` / `pre_auth` |
| ip_address | inet | **Нет** | IP клиента. **NOT NULL**: каждый вердикт защиты привязан к IP — это и есть объект анализа/блока. Для account-вердиктов IP — источник атаки. Nullable не нужен |
| subject_hash | bytea | Да | HMAC учётки/pre_auth (для account/pre_auth-вердиктов) |
| reason | text | Нет | Человекочитаемая причина |
| details | jsonb | Да | Счётчики, порог, окно |
| blocked_until | timestamptz | Да | До какой времени действует блок |
| created_by | text | Нет | `system` / имя админа |

**`security_event_type`:**

| Значение | Когда |
|----------|-------|
| ip_blocked | Сработал порог по IP (pre_auth/час, OTP-отказы, login-попытки) → блок на N минут |
| ip_unblocked | Блок истёк или снят вручную (админ-ручка) |
| account_locked | Превышен порог неудачных логинов на учётку |
| account_unlocked | Разблокировка (админ-ручка) |
| risk_alert | Аномальный паттерн (много pre_auth, мало завершений; бот-сигнатура) |
| manual_block | Действие админа |

**Триггеры записи (когда «сигнал взлома» matures в вердикт):**
- Превышен rate-limit порог → решение блока → `block:ip:{ip}` в Valkey (TTL) + асинхронный `security_events.ip_blocked`.
- Порог неудачных логинов на учётку → `account_locked` (+ блокировка в Keycloak).
- Паттерн «много pre_auth / мало успешных завершений» → `risk_alert` + алерт.
- Админ снял блок (ручка) → `account_unlocked` / `ip_unblocked`.

**Индексы:** `(created_at)`; `(ip_address, created_at)`; `(subject_hash)`. **Без FK** — таблица переживает всё.

**Retention:** 1 год (security-артефакт).

### 4.4 `outbox` — отложенная публикация событий (transactional outbox)

Механизм надёжной доставки доменных событий (`UserRegisteredEvent`, `LoginSucceededEvent`, security-вердикты) подписчикам — `audit/`, batch-writer'у `security_events`. Событие пишется в `outbox` **в той же транзакции, что и данные** (атомарность: событие либо фиксируется вместе с успехом, либо не фиксируется вовсе — «событие об откатанной регистрации» невозможно). Фоновый outbox-воркер (Celery) забирает unpublish-нутые строки и публикует их в event bus; при падении — повтор (at-least-once). Use Case в request-path event bus не трогает.

| Колонка | Тип | Nullable | Описание |
|---------|-----|----------|----------|
| id | uuid | Нет | PK, UUID v7 |
| event_type | text | Нет | Тип события (`UserRegisteredEvent`, `LoginSucceededEvent`, ...) |
| payload | jsonb | Нет | Тело события (без ПДн в открытом виде — только идентификаторы/HMAC) |
| created_at | timestamptz | Нет | Момент записи (в транзакции с данными) |
| published_at | timestamptz | **Да** | Момент публикации воркером. NULL — не опубликовано |

**Индексы:** `(published_at) WHERE published_at IS NULL` — выборка unpublish-нутых.

**Lifecycle:** вставка — в транзакции Use Case'а; публикация — outbox-воркером (Celery, Valkey-брокер); после публикации `published_at` проставляется, строка остаётся как журнал доставки (retention — по Q6, вместе с security_events — 1 год).

### 4.5 Чего НЕ будет

- Таблиц anonymous pre_auth / registration_flows / registration_otps / registration_attempts — всё это ephemeral в Valkey и логах.
- Анонимных сессий в `auth_sessions`.
- Таблицы паролей/credentials (пароль только в Keycloak).
- Синхронной записи на публичных ручках (кроме успехов и асинхронных вердиктов).
- Публикации событий в event bus из request-path Use Case'а (только через outbox, см. 4.4).

---

## 5. Сценарии

### 5.1 Регистрация — полный цикл (happy path)

```
[Vue]                        [ex-service]                [Keycloak]      [Valkey]        [Postgres]
  │ 1. POST /registration/email │                        │               │                │
  ├────────────────────────────>│ rate limit ────────────┼──────────────>│                │
  │                             │ проверка email ───────>│               │                │
  │                             │ pre_auth + email-OTP ──────┼──────────────>│ (KC шлёт email)│
  │                             │ отправка SMS (async)   │               │                │
  │ 201 + cookie reg_pre_auth       │                        │               │                │
  │<────────────────────────────┤                        │               │                │
  │ 2. POST /registration/email/verify                    │               │                │
  ├────────────────────────────>│ OTP verify (KC) ───────>│               │                │
  │ 200 {step: phone}           │                        │               │                │
  │<────────────────────────────┤                        │               │                │
  │ 3. POST /registration/phone │ pre_auth + SMS-OTP ────────┼──────────────>│                │
  │ 4. POST /registration/phone/verify                   │               │                │
  │ 5. POST /registration/profile │ валидация ФИО/пароль │               │                │
  ├────────────────────────────>│ создать пользователя ─>│               │                │
  │                             │ credentials + атрибуты │               │                │
  │                             │ INSERT users ──────────┼───────────────┼───────────────>│
  │                             │ INSERT auth_sessions ──┼───────────────┼───────────────>│
  │                             │ pre_auth → completed (кеш) │               │                │
  │                             │ audit-событие (async)  │               │                │
  │ 201 + refresh cookie        │                        │               │                │
  │<────────────────────────────┤                        │               │                │
  │ 6. Редирект в /dashboard    │                        │               │                │
```

### 5.2 Регистрация — шаг 1. `POST /api/v1/registration/email`

**Тело:** `{ "email": "user@company.ru" }`

1. Валидация формата email (Pydantic `EmailStr`).
2. **Rate limit (Valkey, до всего остального):** ≤ 3 OTP-запросов/час на email; ≤ 5 pre_auth-созданий/час на IP. Превышение → `429`.
3. Проверка занятости email в Keycloak (admin API). **Занят → `201` с тем же ответом, что и при успехе** (никаких признаков регистрации email — решение Q1, user enumeration закрыт). Факт занятости — только в лог.
4. Создание pre_auth в Valkey: `type=registration`, `step=email`, email (шифр.), IP, UA, TTL 30 мин. Set-Cookie `reg_pre_auth`.
5. Email-OTP: через Keycloak (realm SMTP). Если email занят — OTP не отправляем, но ответ тот же (`201`).

**Ответ:** `201 { "step": "email_otp_sent" }` + cookie.
**Ошибки:** `422 validation_error`, `429 rate_limited`, `503 provider_unavailable`.

### 5.3 Регистрация — шаг 2. `POST /api/v1/registration/email/verify`

**Тело:** `{ "code": "123456" }`

1. pre_auth из cookie: `status=active`, `step=email`, TTL не истёк — иначе `403 flow_expired` / `409 invalid_step`.
2. OTP: проверить TTL и `attempts < max_attempts`.
3. Проверка кода (Keycloak verify-email). Успех → `email_verified=true`, `step=email_verified`, sliding TTL. Провал → `attempts++`, лог; исчерпан → нужен resend (шаг 1).

**Ответ:** `200 { "step": "phone" }`.
**Ошибки:** `401 invalid_otp`, `410 otp_expired`, `429 otp_attempts_exceeded`, `403 flow_expired`.

### 5.4 Регистрация — шаг 3. `POST /api/v1/registration/phone`

**Тело:** `{ "phone": "+79991234567" }`

1. Валидация E.164. 2. Rate limit. 3. Проверка занятости телефона в Keycloak (занят → тот же `201`, что и успех). 4. `UPDATE pre_auth`: телефон, `step=phone`. 5. SMS-OTP канала `phone` (ex-service → SMS-шлюз, async).

**Ответ:** `201 { "step": "phone_otp_sent" }`.

### 5.5 Регистрация — шаг 4. `POST /api/v1/registration/phone/verify`

Аналогично шагу 2. Успех → `phone_verified=true`, `step=phone_verified`.

### 5.6 Регистрация — шаг 5. `POST /api/v1/registration/profile`

**Тело:**
```json
{
  "last_name": "Иванов",
  "first_name": "Иван",
  "middle_name": "Иванович",
  "password": "Str0ngP@ssw0rd!",
  "password_confirm": "Str0ngP@ssw0rd!"
}
```

- `last_name`, `first_name` — обязательные; `middle_name` — **опциональный** (у части ФИО отчества нет).
- Валидация каждого поля: только буквы/дефисы/пробелы, ≤ 128 символов, без цифр; суммарная длина ≤ 256.

**Логика:**
1. pre_auth из cookie: `status=active`, `step=phone_verified` (оба канала подтверждены) — иначе `403 flow_expired` / `409 invalid_step`.
2. Валидация ФИО (см. выше) и пароля: ≥ 12 и ≤ 128 символов; complexity (цифра + заглавная + строчная + спецсимвол); `password == password_confirm`.
3. **Создание в Keycloak** (admin API): `POST /users` (username=email, `firstName`, `lastName`, `emailVerified=true`, attributes: `middle_name`, `phone`, `phone_verified`) → `PUT /users/{id}/credentials`.
4. **Транзакция UoW (Postgres) — единственная запись в БД за всю регистрацию:**
   - `INSERT users` (keycloak_user_id, `last_name`, `first_name`, `middle_name`, email, телефон, `status=pending_verification`);
   - `INSERT auth_sessions` (user_id, device_info, expires_at);
   - `INSERT outbox` (event_type=`UserRegisteredEvent`, payload — user_id, email, device_info) — в той же транзакции; публикацию асинхронно обеспечивает outbox-воркер (см. 4.4, 6.3);
   - pre_auth → `completed` в Valkey.
5. Токены: password grant в Keycloak; refresh → HttpOnly cookie `refresh_token`; access — в теле ответа.
6. Редирект фронтенда в `/dashboard`.

**Распределённая транзакция (Keycloak ≠ Postgres):** сначала Keycloak, потом БД. Если БД упала — компенсация: удалить пользователя Keycloak (best-effort); если и она упала — pre_auth `failed`, лог + ИБ-алерт, ручной разбор.

**Расшифровка ПДн из pre_auth:** на шаге 5 ex-service читает pre_auth из Valkey по cookie `reg_pre_auth`, расшифровывает `email_enc` и `phone_enc` (Fernet, ключ из env), валидирует ФИО и пароль, создаёт пользователя в Keycloak, затем пишет в `users` (открытым текстом — это персистентное хранилище с контролем доступа). pre_auth помечается `completed`, ключ в Valkey живёт ещё 30 мин (sliding TTL), потом исчезает.

**Ответ:** `201 { "user": {...}, "access_token", "expires_in" }` + cookie `refresh_token`.
**Ошибки:** `422`, `400 weak_password`, `403 flow_expired`, `409 invalid_step`, `503`.

### 5.7 Регистрация — lifecycle и очистка

- **pre_auth (Valkey):** живёт по sliding TTL (30 мин). Если 30 минут нет активности — ключ исчезает из Valkey автоматически. Cleanup-job не нужен — Valkey сам чистит по TTL.
- **`auth_sessions` (Postgres):** создаётся при успехе (вход/регистрация), закрывается при logout/revoke/истечении. **Не удаляется — это журнал.** Фоновая задача (Celery) закрывает активные сессии с истёкшим таймаутом: `UPDATE auth_sessions SET status = 'expired', ended_at = now() WHERE status = 'active' AND (last_activity_at + 30 мин < now() OR expires_at < now())`. Это не «очистка», а закрытие — записи остаются в таблице как история.
- **Анти-бот:** rate-limit до записи, state-машина, IP-блоки, мониторинг (раздел 7.2).

### 5.8 Вход: `POST /api/v1/authz/login`

**Тело:** `{ "login", "password" }`, public.

1. Проверка IP-блока (Valkey) → `429`, если заблокирован.
2. **Rate limit (Valkey):** ≤ 5 попыток/мин на IP; ≤ 10 неудач/час на учётку (по `login_hash`).
3. Password grant в Keycloak.
4. **Провал:** `401 invalid_credentials`, счётчик неудач, лог (ip, ua, login_hash — без пароля). Keycloak brute-force detection (realm): 5 неудач → блокировка 15 мин.
5. **Успех (пароль верен):** pre_auth `type=login`, `step=otp_pending`; сохранён `keycloak_sid` из сессии Keycloak; SMS-OTP на телефон учётки (ex-service → шлюз, async); `200 { "step": "otp" }` + cookie `login_pre_auth`. **Сессия ex-service ещё не создана** — она появится только после OTP.

> Пароль и OTP — два независимых фактора. Password grant Keycloak не создаёт «рабочую» сессию для API: до OTP никаких токенов клиенту не выдаём.

### 5.9 Подтверждение OTP при входе: `POST /api/v1/authz/login/verify`

**Тело:** `{ "code": "123456" }`

1. pre_auth `type=login`, `step=otp_pending` из cookie `login_pre_auth`.
2. SMS-OTP verify (та же механика, что у регистрации).
3. Успех → создать `auth_sessions` (user_id из pre_auth, device_info, expires_at, **`keycloak_sid`**), refresh → cookie, access → тело, pre_auth → `completed`. Audit `LoginSucceededEvent`.

**Ошибки:** `401 invalid_otp`, `410 otp_expired`, `429 otp_attempts_exceeded`, `403 flow_expired`.

### 5.10 Refresh: `POST /api/v1/authz/refresh`

1. По cookie `refresh_token`. Проверить, что сессия активна в `auth_sessions` — иначе `401 session_revoked`.
2. Refresh grant в Keycloak с ротацией (realm: Refresh Token Rotation = On).
3. Новый refresh → в ту же cookie; новый access → в тело.

### 5.11 Fail-closed при недоступном Valkey (решение Q15)

**Что происходит:** Valkey — единственный носитель rate-limit и IP-блоков. Если он недоступен:
1. **Public-эндпоинты** (`/registration/*`, `/authz/login*`) → `503 provider_unavailable`. Лучше временно отказать, чем разрешить неограниченный перебор.
2. **Авторизованные эндпоинты** (проверка JWT + `auth_sessions`) работают: JWT валидируется локально (подпись Keycloak), проверка сессии — в Postgres. Valkey для них не нужен.
3. **Health-check** `/health` помечает деградацию (Valkey down).
4. **Алерт** ИБ/дежурной: «Valkey недоступен, публичные ручки в fail-closed».
5. **Восстановление:** Valkey поднялся → счётчики/блоки заново накапливаются (ephemeral, это нормально). Короткие IP-блоки, снятые при рестарте, при новых попытках срабатывают снова.

**Обоснование для ИБ:** fail-open означал бы, что при атаке на Valkey (или её плановом рестарте) перебор паролей получает зелёный свет. Fail-closed — временная недоступность регистрации/входа вместо компрометации.

### 5.12 Logout: `POST /api/v1/authz/logout`

1. `auth_sessions.status = revoked`, `ended_at = now()`.
2. Отзыв refresh-токена в Keycloak (revocation endpoint) + закрытие Keycloak-сессии по `keycloak_sid` (см. 3.4.5).
3. Очистка cookie. Сессия остаётся в журнале.

### 5.13 Расследование инцидента

**Сценарий:** ИБ-аналитик видит подозрительную активность (всплеск неудачных логинов / странный паттерн pre_auth). Порядок действий:

1. **Loki** — таймлайн: все попытки входа/регистрации (успех/отказ), IP, UA, request_id. Отсюда — что происходило и когда.
2. **`security_events`** — какие вердикты защиты сработали (ip_blocked, account_locked, risk_alert), с порогами и счётчиками.
3. **`auth_sessions`** — какие сессии созданы/отозваны, с каких устройств, ключевые `keycloak_sid`.
4. **Keycloak Admin** — UserSession по `sid`, история аутентификаций, состояние учётки.

**Ответ на вопрос «что и где смотрим» — сводная таблица в 3.4.7.**

### 5.14 Блокировка пользователя по сессии (админ, токен ещё жив)

**Сценарий:** админ/ИБ решает заблокировать пользователя. Токен Keycloak ещё валиден (до 5 мин), но доступ надо cut.

1. `UPDATE auth_sessions SET status = 'revoked', ended_at = now() WHERE id = <session_id>`.
2. При следующем запросе сервер не найдёт активную сессию → `401`. Фронтенд получит `401` и сделает logout (очистит cookie).
3. Токен Keycloak останется валиден ещё до 5 минут, но **наши API его не пустят** — проверка сессии в `auth_sessions` блокирует доступ.
4. **Дополнительно (опционально):** отозвать refresh-токен в Keycloak (revocation endpoint) и закрыть Keycloak-сессию по `sid` — тогда даже refresh не сработает. Для «сразу cut доступ» достаточно `auth_sessions.status = revoked`.

### 5.15 Компенсация при частичном сбое регистрации (Keycloak ≠ Postgres)

**Сценарий:** пользователь создан в Keycloak, но транзакция БД упала.

1. **Порядок:** сначала Keycloak, потом БД.
2. **При сбое БД:** удалить пользователя Keycloak (best-effort, admin API).
3. **При сбое компенсации:** pre_auth `failed` + лог + ИБ-алерт + ручной разбор (см. Q12 — открытый вопрос).
4. **Детект рассинхрона:** «есть в KC, нет в БД» — инцидент данных (лог + ИБ-алерт, см. Q13).

### 5.16 Сброс пароля / разблокировка админом

**Сценарий:** админ разблокирует учётку или IP через Swagger-ручку `POST /api/v1/admin/unblock` (без UI, пока фронт не готов).

1. Параметры: `{ "type": "ip" | "account", "identifier": "..." }`.
2. Удалить `block:ip:{IP}` или `block:acct:{HMAC_LOGIN}` из Valkey.
3. Записать `ip_unblocked` / `account_unlocked` в `security_events` (асинхронно).

---

## 6. Нефункциональные требования

### 6.1 Производительность

- Операции pre_auth/OTP/rate-limit: < 10 мс (Valkey).
- Создание пользователя в Keycloak: < 500 мс p95.
- Отправка SMS: асинхронно, не в request-cycle.
- Полный цикл регистрации: < 30 секунд пользовательского времени.

### 6.2 Таймауты

- pre_auth (регистрация/вход): 30 мин sliding-неактивности.
- OTP: 5 мин.
- Access-токен: 5 мин. Refresh-токен: 30 дней, ротация.
- Keycloak SSO Session Idle / Max: 30 мин / 24 ч (realm, источник правды для токенов — см. 3.4.5).
- Активная сессия (`auth_sessions`): 30 мин неактивности / 24 ч абсолютных.
- IP-блок: 15 мин – 1 час (конфигурируемо).

### 6.3 Фоновые задачи

- **Истечение сессий:** `auth_sessions` активные с истёкшим таймаутом → `expired`.
- **Асинхронная запись security_events** через event bus / очередь (Celery + Valkey-брокер).
- **Outbox-воркер:** забирает unpublish-нутые события из `outbox` (см. 4.4) и публикует их в event bus (атомарная доставка событий подписчикам: audit, security_events-writer).
- **Отправка OTP** (Keycloak email / SMS-шлюз) — асинхронно, не в request-cycle.
- Cleanup pre_auth в БД не нужен (pre_auth в кеше).

### 6.4 Логирование и аудит

- Все события (создание pre_auth, шаги, OTP sent/verified/failed, rate-limit, блокировки) — структурные логи (Loki), с request_id, без ПДн в открытом виде.
- Успехи регистрации/входа и вердикты защиты — БД + audit.
- Пароль никогда не логируется. Email/телефон/ФИО — только HMAC-хеши в логах.
- `device_info` сессии: IP/user_agent по правилам маскирования логгера.

---

### 6.5 Middleware

- **Стек:** pure-ASGI middleware (не `BaseHTTPMiddleware`), по одному классу на файл, каталог `src/app/core/middleware/`. Регистрация — `app.add_middleware(...)` в `main.py`, порядок — самый внешний добавляется последним.
- **`RequestIdMiddleware`** (`core/middleware/request_id.py`, сейчас в `core/logger.py`): request-id трассировка запрос→лог→ответ (D-02). Вынести из `logger.py` в `core/middleware/` — логгер занимает конфигурацию + маскирование, middleware — отдельная ответственность. Документ: `docs/middleware/request-id.md`.
- **Планируется:** rate-limit + IP-блоки middleware (пункт 5 ТЗ 10.1: проверка `block:ip:{IP}` в Valkey перед публичными ручками → `429`, fail-closed — сценарий 5.11). Каталог `core/middleware/` — его дом: все middleware лежат рядом, `logger.py` остаётся про логирование.
- **Правило:** middleware не содержит бизнес-логики; ошибки → `Err`-формат API (раздел «Формат ошибок»), не `raise`.

## 7. Вопросы информационной безопасности

### 7.1 Хранение OTP-кодов

**Риск:** утечка кеша с OTP в открытом виде.
**Решение:** только `code_hash` (argon2id — slow hash). Проверка constant-time. TTL 5 мин + лимит attempts (5) делают перебор 6-значного кода (10^6) бесперспективным.
**Остаточный риск:** при компрометации Valkey атакующий видит хеши, не коды.

### 7.2 Заброс ботами и перебор паролей (главный риск)

**Риск:** боты/перебор валят публичные ручки и клаут БД или Valkey.
**Решение (слоями):**
1. **БД не трогается на публичных ручках** — перебор не может её нагрузить (запись только на успех).
2. Rate-limit **до дорогих операций** (Valkey, счётчики окон): pre_auth/час на IP, OTP/час, логины/мин.
3. State-машина + cookie pre_auth: отсев «мусорных» запросов дёшево.
4. IP-блоки с TTL: сработал порог → блок на N минут (middleware отсекает дальше).
5. Keycloak brute-force detection (per-account) + свой счётчик неудач на учётку.
6. Мониторинг: алерты на всплеск pre_auth-созданий, `otp_sent` без `otp_verified`, много pre_auth / мало завершений.
7. Опционально: CAPTCHA после порога, honeypot-поле (идеи ИБ, раздел 9).
**Valkey под нагрузкой:** Valkey in-memory и быстрый; rate-limit отсекает запросы дешёвой проверкой до тяжёлых операций; лимит соединений.
**Fail-closed:** Valkey недоступен → public-эндпоинты `503` (лучше отказать, чем разрешить неограниченный перебор). Сценарий — 5.11.
**Остаточный риск:** распределённые боты с ротацией IP — частично гасятся CAPTCHA/мониторингом; Accepted Risk с алертом.

### 7.3 Потеря анонимного состояния (Valkey restart/flush)

**Риск:** рестарет Valkey → незавершённые регистрации/входы теряются, IP-блоки пропадают.
**Решение:** приемлемо — пользователь начинает заново; блокировки короткие, при новых попытках срабатывают снова. Valkey не должен включать персистентность для этих ключей (ephemeral).
**Для ИБ:** это осознанный trade-off — состояние не персистентно, но и не является источником истины для расследований (расследование — по логам, см. 3.4.7).

### 7.4 ПДн в кеше

**Риск:** email/телефон в Valkey — ПДн.
**Решение:** шифруются на приложении (Fernet, ключ из env — см. Q11), TTL 30 мин, Valkey только во внутренней сети с AUTH, без RDB/AOF-дампа для этих ключей. В логах и БД — только HMAC-хеши.
**HMAC, не голый SHA-256:** email/телефон имеют низкую энтропию, голый хеш перебирается словарём.

### 7.5 User enumeration (закрыт — решение Q1)

**Решение:** на все запросы регистрации — одинаковый `201` и одинаковый текст, независимо от занятости email/телефона. Признак регистрации не раскрывается. Факт занятости — только в лог для ИБ-аналитики.

### 7.6 Слабые пароли

Минимум 12 символов; complexity (4 класса символов); максимум 128 (DoS на хеширование); пароль не логируется. Проверка на компрометацию (HIBP) — **идея для ИБ, не MVP** (раздел 9).

### 7.7 XSS и хранение токенов

Access — только в памяти JS; refresh — HttpOnly cookie (Secure, SameSite=Strict, узкий Path); CSRF-защита; CSP.

### 7.8 Перехват токенов (MITM)

TLS 1.2+ везде, HSTS; refresh только в HttpOnly cookie; access в `Authorization: Bearer` (не в query-string).

### 7.9 Session fixation / подмена pre_auth

- `pre_auth_id` и `session_id` — UUID v7, серверные, неугадываемые.
- Каждый запрос проверяет `step` и cookie: перепрыгнуть шаг нельзя (`409 invalid_step`).
- После успеха pre_auth закрывается, создаётся новая сессия с новым id.

### 7.10 Аудит и расследования

- **Сырые события** (все попытки/отказы) — Loki (LogQL, request_id, retention).
- **Вердикты защиты** — `security_events` (append-only).
- **Успехи** — `users`, `auth_sessions` + audit-события.
- Сценарий расследования — раздел 5.13, сводная таблица в 3.4.7.

### 7.11 Keycloak как единая точка отказа

Health-check в `/health`; retry при создании пользователя; circuit breaker (опционально); алерты. Регистрация при недоступности Keycloak невозможна — Accepted Risk.

### 7.12 Распределённая транзакция (Keycloak + Postgres)

Создание пользователя и запись в БД — не одна транзакция. Порядок: сначала Keycloak, потом БД; при сбое БД — удаление пользователя KC best-effort; при сбое компенсации — pre_auth `failed` + алерт + ручной разбор. Сценарий — 5.15.

---

## 8. Принятые решения (по ответам на вопросы)

| # | Вопрос | Решение |
|---|--------|---------|
| Q1 | User enumeration | **`201` всегда**, одинаковый ответ вне зависимости от занятости email/телефона. Признак не раскрываем. |
| Q2 | OTP-канал телефона | **SMS** (основной и единственный канал). |
| Q3 | Доставка email-OTP | **Keycloak** (realm SMTP, встроенный email-OTP). Стандартное — через Keycloak. SMS-шлюз ex-service — только для телефона. |
| Q4 | Проверка утёкших паролей (HIBP) | **Не в MVP.** Перенесено в «идеи для ИБ» (раздел 9). |
| Q5 | OTP при входе | **Всегда с кодом (SMS).** Пароль + OTP — два фактора. |
| Q6 | Retention | `security_events` — 1 год; логи (Loki) — 90 дней; `auth_sessions` — не удаляются (журнал). Batch-writer отказов в БД — **не нужен** (сырые события в Loki). |
| Q7 | IP-блок + админ-разблокировка | Блок 15–60 мин (конфигурируемо). **Админ-разблокировка — ручка `POST /api/v1/admin/unblock` из Swagger** (без UI, пока фронт не готов): снимает `block:ip` / `block:acct` в Valkey + пишет `account_unlocked`/`ip_unblocked` в `security_events`. |
| Q8 | Гейтинг до верификации анкеты | **Отложен (2026-12-15).** Ролевая модель решается позже; в итерациях draft.md не реализуем. До верификации — никаких ограничений в рамках этих change'ов (ролевая модель — отдельный future change). |
| Q9 | Refresh-ротация | **Открыт — поясняю.** «Refresh Token Rotation» — настройка Keycloak: при каждом обновлении access-токена выдаётся **новый** refresh-токен, а старый отзывается. Это защита от кражи refresh-токена (украденный становится бесполезен после первой ротации). Рекомендация: **On** (включить в realm). |
| Q10 | Таймауты сессий + синхронизация с Keycloak | **Решение в 3.4.5.** Access/refresh-таймауты — в Keycloak (realm: SSO Idle 30 мин / Max 24 ч, Rotation On). `auth_sessions`-таймауты (30 мин неактивности / 24 ч) — в ex-service, как журнал и контроль. Связка через `sid` (UNIQUE в `auth_sessions`). Один источник истины по активным сессиям — Keycloak; наша таблица — журнал/UI. |
| Q11 | Шифрование ПДн в кеше | **Решено (2026-12-15):** Fernet (cryptography), ключ из env (`PRE_AUTH_ENCRYPTION_KEY`, как остальные секреты). KMS — не овер-инжиниринг для локальной разработки. |
| Q12 | Компенсация при частичном сбое регистрации | **Решено (2026-12-15):** удалить пользователя KC best-effort; если компенсация упала — pre_auth `failed` + лог + ИБ-алерт + ручной разбор. Подтверждено. |
| Q13 | Keycloak-пользователь есть, локального профиля нет | **Подтверждено:** локальный профиль есть в `users` (создаётся при регистрации). Рассинхрон — инцидент данных: ленивое создание + ИБ-алерт. |
| Q14 | Связка сессии с токенами Keycloak | **Решение в 3.4.5/3.4.7.** Хранить `keycloak_sid` (UNIQUE) в `auth_sessions`. Сценарии расследования — раздел 5.13, таблица 3.4.7. |
| Q15 | Fail-closed при недоступном Valkey | **Решение в 5.11.** Public-эндпоинты → `503`; авторизованные работают; алерт; восстановление — счётчики накапливаются заново. |

---

## 9. Идеи для ИБ (вне MVP)

- **Проверка паролей на компрометацию** (HaveIBeenPwned k-anonymity API или локальный список топ-N утёкших паролей). В MVP — только complexity-требования. Заложить в бэклог ИБ.
- **CAPTCHA** после порога неудачных OTP-попыток / pre_auth-созданий с IP.
- **Honeypot-поле** в формах регистрации (скрытое поле для ботов).
- **Риск-скоринг входа** (устройство/IP/гео) вместо бинарного «OTP всегда / никогда» — если потом захотим смягчить OTP для доверенных устройств.
- **Уведомления пользователю** о входе с нового устройства (email/SMS) — при всегда-OTP может быть избыточно, но для «доверенных устройств» из бэклога — актуально.

---

## 10. ТЗ для агента

### 10.1 Реализовать

1. **Общий механизм anonymous pre_auth** (Valkey): создание/шаги/завершение pre_auth, cookie `reg_pre_auth`/`login_pre_auth`, state-машины для `registration` и `login`.
2. **Модуль `registration`:** 5 use case'ов (email, email/verify, phone, phone/verify, profile). Email-OTP через Keycloak, SMS-OTP через шлюз.
3. **Модуль `authz`:** login (пароль → **всегда SMS-OTP**), login/verify, refresh, logout, rate-limit.
4. **OTP-сервис:** генерация (SMS-канал), argon2id-хеш, лимиты попыток, resend, отправка (async). Email-канал — через Keycloak.
5. **Rate-limit + IP-блоки:** Valkey-счётчики до дорогих операций; middleware проверки блока (каталог `core/middleware/`, см. 6.5); fail-closed (сценарий 5.11).
6. **Интеграция Keycloak:** admin-адаптер (создание пользователя, credentials, атрибуты, поиск по email/телефон), email-OTP провайдер, password/refresh grant, revocation, закрытие сессии по `sid`. Боевой + mock.
7. **Таблицы + миграции Alembic:** `users` (last_name/first_name/middle_name), `auth_sessions` (+ `keycloak_sid` UNIQUE), `security_events` (раздел 4).
8. **Асинхронная запись security_events** по триггерам (ip_blocked, account_locked, account_unlocked, risk_alert) через event bus / очередь.
9. **Админ-ручка разблокировки:** `POST /api/v1/admin/unblock` (IP / учётка), Swagger-only, пивет `account_unlocked`/`ip_unblocked`.
10. **Фоновые задачи:** истечение сессий, async-отправка OTP.
11. **Шифрование ПДн в кеше** (Fernet, по решению Q11).
12. **События/аудит:** `UserRegisteredEvent`, `LoginSucceededEvent`, `LoginFailedEvent`, security-вердикты.
13. **Тесты:** unit (use case + FakeUoW + FakeValkey + FakeKeycloakPort), integration (httpx + тестовая БД + mock), на каждый Err-сценарий.

### 10.2 Не реализовывать в этой итерации

- Верификация анкеты, роли/приглашения в организации.
- Смена/восстановление пароля.
- Прямой Keycloak flow на фронтенде.
- Персистентность анонимного состояния.
- UI админ-ручек (Swagger-only).
- Проверка паролей на компрометацию (идея ИБ, раздел 9).

### 10.3 Критерии приёмки

1. Полный цикл регистрации: email → email-OTP → телефон → SMS-OTP → профиль → токены → `/dashboard`.
2. Полный цикл входа: пароль → **SMS-OTP (всегда)** → сессия → токены.
3. Регистрация на занятый email/телефон даёт тот же `201`, что и на свободный (user enumeration закрыт).
4. Пропуск шага отсевается (`409 invalid_step`); истёкший pre_auth — `403 flow_expired`.
5. **На публичных ручках (кроме успеха) в Postgres не пишется ни строки** — проверить тестом: серия неудачных логинов/OTP не создаёт записей в `auth_sessions`/`security_events`.
6. Rate-limit срабатывает **до** дорогих операций (Valkey), превышение → `429`.
7. Срабатывание порога → IP-блок в Valkey + асинхронная запись `security_events.ip_blocked`.
8. Админ-ручка снимает блок (IP/учётка) и пишет `account_unlocked`/`ip_unblocked`.
9. Успешная регистрация создаёт `users` (с separated ФИО) + `auth_sessions` (с `keycloak_sid`); успешный вход — `auth_sessions` с `keycloak_sid`.
10. Сессия: login создаёт `auth_sessions`; logout revoke'ит + закрывает Keycloak-сессию по `sid`; запрос с отозванной сессией — `401`.
11. Пароль не логируется; email/телефон в кеше шифруются (Fernet), в логах — только HMAC-хеши.
12. Все ошибки — формат `{"error": {"code", "message", "request_id"}}`.
13. Valkey недоступен → public-эндпоинты `503` (fail-closed); авторизованные эндпоинты работают.
14. Import-linter проходит; unit-тесты покрывают все use case'ы (успех + Err).

### 10.4 Зависимости

- Открытые вопросы Q8, Q11, Q12 — **решены (2026-12-15):** Q8 отложен (ролевая модель позже), Q11 = Fernet + ключ из env, Q12 = удалить KC-пользователя best-effort + алерт.
- Keycloak realm settings (brute force, refresh rotation On, SSO Idle/Max, password policy, service-account клиент, email-OTP провайдер + SMTP) — до интеграционных тестов.
- Valkey (pre_auth/rate-limit) и Celery-брокер — уже в docker-compose.
- SMS-шлюз — **решено (2026-12-15):** mock-адаптер сейчас, боевой провайдер отдельным change'ом при деплое.

---

## 11. Следующие шаги

1. ~~Закрыть открытые Q8, Q11, Q12~~ — решено (2026-12-15), см. §8 и §10.4.
2. ~~Выбрать SMS-провайдера (Q16)~~ — решено: mock-адаптер сейчас.
3. Детальные спечи эндпоинтов по шаблону `docs/templates/api.md`.
4. Спроектировать миграцию Alembic по разделу 4.
5. Описать порты: `KeycloakAdminPort`, `OtpPort`, `RateLimitPort`, `FlowStorePort`, `SmsPort` (+ mock-адаптеры).
6. После согласования — фаза в ROADMAP.md и `/gsd-plan-phase`.