# pre-auth Specification

## Purpose

Единый механизм anonymous-сессий для регистрации и входа: ephemeral-состояние в Valkey (sliding TTL 30 мин), state-машины для двух типов процессов, cookie-механизм, шифрование ПДн в кеше. Модуль-механизм, который переиспользуют модули `registration` и `authz`.

## Requirements

### Requirement: Создание anonymous-сессии

Система SHALL создавать anonymous-сессию при начале многошагового процесса (регистрация или вход). Сессия содержит тип (`registration` или `login`, определяет state-машину), начальный шаг, IP клиента, User-Agent, timestamp создания.

#### Scenario: Успешное создание сессии регистрации

- **GIVEN** пользователь открыл форму регистрации
- **WHEN** вызван метод создания сессии с типом `registration`
- **THEN** система создаёт запись в Valkey с ключом `pre_auth:{pre_auth_id}` (UUID v7)
- **AND** записывает в hash поля: `type=registration`, `step=email`, `ip`, `user_agent`, `created_at`
- **AND** устанавливает TTL 30 минут (sliding)
- **AND** возвращает `pre_auth_id` для установки в cookie

#### Scenario: Успешное создание сессии входа

- **GIVEN** пользователь открыл форму входа
- **WHEN** вызван метод создания сессии с типом `login`
- **THEN** система создаёт запись в Valkey с ключом `pre_auth:{pre_auth_id}` (UUID v7)
- **AND** записывает в hash поля: `type=login`, `step=otp_pending`, `ip`, `user_agent`, `created_at`, `login_hash` (HMAC логина)
- **AND** устанавливает TTL 30 минут (sliding)
- **AND** возвращает `pre_auth_id` для установки в cookie

### Requirement: State-машина регистрации

Система MUST поддерживать state-машину для процесса регистрации: `email → email_verified → phone → phone_verified → completed`. Каждый шаг принимает только определённые переходы; попытка перехода из недопустимого состояния отклоняется.

#### Scenario: Переход email → email_verified

- **GIVEN** сессия имеет `type=registration`, `step=email`
- **WHEN** вызван метод обновления шага на `email_verified`
- **THEN** система проверяет, что текущий шаг `email`
- **AND** обновляет `step=email_verified` в Valkey
- **AND** обновляет TTL (sliding)
- **AND** возвращает успех

#### Scenario: Попытка перехода из недопустимого шага

- **GIVEN** сессия имеет `type=registration`, `step=email`
- **WHEN** вызван метод обновления шага на `phone` (пропущен `email_verified`)
- **THEN** система отклоняет запрос с ошибкой `invalid_step`
- **AND** состояние сессии не изменяется

#### Scenario: Завершение регистрации

- **GIVEN** сессия имеет `type=registration`, `step=phone_verified`
- **WHEN** вызван метод завершения сессии
- **THEN** система помечает сессию как `completed`
- **AND** сессия остаётся в Valkey ещё 30 минут (sliding TTL)
- **AND** возвращает успех

### Requirement: State-машина входа

Система MUST поддерживать state-машину для процесса входа: `otp_pending → completed`. Вход начинается после успешной проверки пароля через Keycloak.

#### Scenario: Создание сессии входа после проверки пароля

- **GIVEN** пользователь ввёл логин и пароль, Keycloak подтвердил учётные данные
- **WHEN** вызван метод создания сессии входа
- **THEN** система создаёт запись с `type=login`, `step=otp_pending`, `login_hash`, `keycloak_sid`
- **AND** устанавливает TTL 30 минут (sliding)

#### Scenario: Завершение входа после OTP

- **GIVEN** сессия имеет `type=login`, `step=otp_pending`
- **WHEN** OTP подтверждён и вызван метод завершения сессии
- **THEN** система помечает сессию как `completed`
- **AND** возвращает `user_id` и `keycloak_sid` из сессии

### Requirement: Sliding TTL для сессий

Система MUST обновлять TTL сессии при каждом действии (создание, обновление шага, завершение). Если 30 минут нет активности — ключ исчезает из Valkey автоматически, сессия считается истёкшей.

#### Scenario: TTL обновляется при обновлении шага

- **GIVEN** сессия создана 10 минут назад, TTL 30 минут
- **WHEN** вызван метод обновления шага
- **THEN** TTL сбрасывается на 30 минут от текущего момента
- **AND** сессия остаётся активной

#### Scenario: Сессия истекла по таймауту

- **GIVEN** сессия создана 31 минуту назад, без активности
- **WHEN** вызван метод чтения сессии
- **THEN** система возвращает ошибку `pre_auth_expired`
- **AND** ключ в Valkey отсутствует (TTL истёк)

### Requirement: Шифрование ПДн в кеше

Система MUST шифровать персональные данные (email, телефон) перед записью в Valkey. Расшифровка выполняется только на приложении (ex-service), ключ шифрования — из переменной окружения `PRE_AUTH_ENCRYPTION_KEY` (Fernet).

#### Scenario: Запись email в зашифрованном виде

- **GIVEN** сессия регистрации содержит email пользователя
- **WHEN** email записывается в Valkey
- **THEN** система шифрует email через Fernet
- **AND** записывает в поле `email_enc` (зашифрованные байты)
- **AND** в логах и БД — только HMAC-хеши (для аудита)

#### Scenario: Чтение email из кеша

- **GIVEN** сессия содержит поле `email_enc`
- **WHEN** система читает сессию для обработки шага регистрации
- **THEN** система расшифровывает `email_enc` через Fernet
- **AND** возвращает email в открытом виде только внутри процесса обработки

### Requirement: Cookie-механизм для двух типов сессий

Система MUST использовать два раздельных cookie: `reg_pre_auth` (регистрация) и `login_pre_auth` (вход), чтобы процессы в разных вкладках не перетёрли друг друга.

#### Scenario: Регистрация и вход в разных вкладках

- **GIVEN** пользователь открыл форму регистрации в одной вкладке и форму входа в другой
- **WHEN** создана сессия регистрации (cookie `reg_pre_auth`)
- **AND** создана сессия входа (cookie `login_pre_auth`)
- **THEN** обе сессии независимы
- **AND** обновление шага регистрации не влияет на сессию входа

#### Scenario: Cookie устанавливается при создании сессии

- **GIVEN** вызван метод создания сессии
- **WHEN** сессия создана и возвращён `pre_auth_id`
- **THEN** система устанавливает cookie с именем `reg_pre_auth` или `login_pre_auth` (в зависимости от типа)
- **AND** cookie содержит `pre_auth_id`, HttpOnly, SameSite=Strict

### Requirement: Public API для потребителей

Система MUST предоставить public API `PreAuthPublicApiProtocol` — единственную точку доступа для модулей `registration` и `authz`. Прямой импорт Valkey-адаптера или repository извне модуля запрещён.

#### Scenario: Модуль registration использует public API

- **GIVEN** модуль `registration` реализует use case создания email-шага регистрации
- **WHEN** use case вызывает метод создания сессии
- **THEN** вызов идёт через `module_registry.resolve(PreAuthPublicApiProtocol)`
- **AND** используется метод `create_session(type="registration", ...)`

#### Scenario: Прямой импорт запрещён

- **GIVEN** модуль `authz` хочет получить доступ к сессии входа
- **WHEN** код пытается импортировать `pre_auth.repository` или `pre_auth.valkey_adapter` напрямую
- **THEN** import-linter отклоняет импорт (нарушение границы модуля)
- **AND** единственный способ — через `PreAuthPublicApiProtocol`

### Requirement: Ошибка при истёкшей сессии

Система MUST возвращать ошибку `pre_auth_expired` при попытке операции с истёкшей сессией (TTL истёк, ключ исчез из Valkey).

#### Scenario: Попытка обновить шаг истёкшей сессии

- **GIVEN** сессия создана 31 минуту назад (TTL истёк)
- **WHEN** вызван метод обновления шага
- **THEN** система возвращает ошибку `pre_auth_expired`
- **AND** пользователь должен начать процесс заново

#### Scenario: Проверка статуса сессии перед OTP

- **GIVEN** сессия входа создана 31 минуту назад
- **WHEN** вызван метод проверки OTP
- **THEN** система сначала проверяет существование сессии
- **AND** возвращает `pre_auth_expired`, если сессия истекла
- **AND** OTP не проверяется (экономия ресурсов)
