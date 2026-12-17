# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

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