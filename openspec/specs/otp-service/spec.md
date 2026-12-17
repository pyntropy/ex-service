# otp-service Specification

## Purpose

OTP-сервис: генерация, хранение (argon2id-хеш в Valkey), проверка и resend одноразовых кодов для SMS-канала (телефон) с лимитом попыток и TTL 5 мин.

## Requirements

### Requirement: Генерация OTP-кода

Система SHALL генерировать 6-значный числовой код (100000–999999), хешировать его argon2id и хранить в Valkey под ключом `otp:{pre_auth_id}:{channel}` (channel = email/phone).

#### Scenario: Успешная генерация

- **GIVEN** pre_auth-сессия создана (registration или login)
- **WHEN** вызван метод send_otp с pre_auth_id и каналом phone
- **THEN** система генерирует 6-значный код
- **AND** хеширует код argon2id
- **AND** записывает в Valkey hash: code_hash, attempts=0, max_attempts=5, sent_at, expires_at
- **AND** устанавливает TTL 5 минут (жёсткий, не sliding)
- **AND** отправляет код через SMS-порт

#### Scenario: Генерация для email-канала

- **GIVEN** pre_auth-сессия типа registration
- **WHEN** вызван send_otp с каналом email
- **THEN** код генерируется и сохраняется под ключом `otp:{pre_auth_id}:email`
- **AND** ключ `otp:{pre_auth_id}:phone` не затрагивается (независимые каналы)
- **AND** код отправляется через EmailPort (mock/smtp)

### Requirement: Проверка OTP-кода

Система SHALL проверять введённый код через argon2id verify (constant-time). Провал увеличивает attempts; успех удаляет ключ из Valkey.

#### Scenario: Успешная проверка

- **GIVEN** OTP-код отправлен (ключ exists в Valkey)
- **WHEN** вызван verify_otp с правильным кодом
- **THEN** argon2id verify возвращает true
- **AND** ключ удаляется из Valkey (код больше не нужен)
- **AND** возвращается Ok

#### Scenario: Неверный код

- **GIVEN** OTP-код отправлен
- **WHEN** вызван verify_otp с неверным кодом
- **THEN** argon2id verify возвращает false
- **AND** attempts увеличивается на 1
- **AND** возвращается Err(InvalidOtpCode)

#### Scenario: Исчерпан лимит попыток

- **GIVEN** attempts >= max_attempts (5)
- **WHEN** вызван verify_otp (любой код)
- **THEN** возвращается Err(MaxAttemptsExceeded)
- **AND** требуется resend для нового кода

#### Scenario: Истёкший код

- **GIVEN** TTL 5 мин истёк (ключ исчез из Valkey)
- **WHEN** вызван verify_otp
- **THEN** возвращается Err(OtpExpired)

### Requirement: Resend OTP

Система SHALL перезаписывать запись: новый code_hash, attempts=0, новые sent_at/expires_at, новый TTL 5 мин. Старый код становится недействительным.

#### Scenario: Успешный resend

- **GIVEN** OTP-код отправлен (attempts > 0 или истёк)
- **WHEN** вызван resend_otp с pre_auth_id и каналом
- **THEN** генерируется новый код
- **AND** attempts сбрасывается в 0
- **AND** sent_at/expires_at обновляются
- **AND** TTL обновляется на 5 мин
- **AND** новый код отправляется через SMS-порт

### Requirement: SMS-порт

Система SHALL отправлять OTP-код через SmsPort (mock-адаптер сейчас, боевой провайдер — отдельный change).

#### Scenario: Mock-адаптер отправляет код

- **GIVEN** SMS-порт — MockSmsAdapter
- **WHEN** вызван send с телефоном и кодом
- **THEN** код «отправлен» (лог в Loki, без реальной отправки)
- **AND** возвращается Ok

### Requirement: Публичный API

Система SHALL предоставить OtpPublicApiProtocol с методами send_otp, verify_otp, resend_otp.

#### Scenario: Регистрация и вход используют один API

- **GIVEN** модуль registration или authz
- **WHEN** нужен OTP для верификации
- **THEN** вызывается OtpPublicApiProtocol.send_otp/verify_otp/resend_otp
- **AND** ошибки маппятся в HTTP-статусы роутером потребителя

### Requirement: Email-порт (отправка email-OTP)

Система MUST отправлять OTP-код на email через EmailPort с выбором провайдера через env `EMAIL_PROVIDER` (mock/smtp). Боевой SMTP-адаптер — через `aiosmtplib`; mock-адаптер логирует код в Loki без реальной отправки.

#### Scenario: Mock-адаптер отправляет код

- **GIVEN** EMAIL_PROVIDER=mock (дефолт)
- **WHEN** send_otp вызван с каналом email
- **THEN** код «отправлен» (лог в Loki: email + код, как SMS)
- **AND** возвращается Ok

#### Scenario: Боевой SMTP-адаптер отправляет код

- **GIVEN** EMAIL_PROVIDER=smtp и валидные SMTP-переменные
- **WHEN** send_otp вызван с каналом email
- **THEN** код отправлен через SMTP (aiosmtplib)
- **AND** при ошибке SMTP — Err(ProviderUnavailable)

#### Scenario: Email-канал в send_otp и resend_otp

- **GIVEN** канал email (регистрация/вход)
- **WHEN** вызван send_otp или resend_otp
- **THEN** код сохраняется в Valkey и отправляется через EmailPort
- **AND** при Err(ProviderUnavailable) — Err наружу (код не доставлен)
