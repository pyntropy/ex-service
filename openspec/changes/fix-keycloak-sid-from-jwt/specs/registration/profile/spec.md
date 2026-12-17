# Spec Delta

## MODIFIED Requirements

### Requirement: Транзакция БД (users + auth_sessions + outbox)

Система SHALL записывать в БД в одной транзакции UoW: `INSERT users` (keycloak_user_id, ФИО, email, phone, status=pending_verification), `INSERT auth_sessions` (user_id, device_info, expires_at, keycloak_sid — claim `sid` из access_token Keycloak, полученного по password grant), `INSERT outbox` (UserRegisteredEvent, published_at=NULL). Событие публикуется только после commit (transactional outbox). Password grant выполняется ДО транзакции БД.

#### Scenario: Успешная транзакция

- **WHEN** пользователь создан в Keycloak и password grant вернул токены
- **THEN** система записывает users + auth_sessions + outbox одной транзакцией
- **AND** auth_sessions.keycloak_sid = claim `sid` из access_token Keycloak
- **AND** UserRegisteredEvent зафиксирован в outbox (published_at=NULL)

#### Scenario: Сбой БД после Keycloak

- **WHEN** транзакция БД упала после создания пользователя в Keycloak
- **THEN** система удаляет пользователя Keycloak (best-effort)
- **AND** при сбое компенсации помечает pre_auth failed
- **AND** возвращает `500 internal_error`

#### Scenario: sid отсутствует в access_token

- **WHEN** password grant вернул токены без claim `sid`
- **THEN** система возвращает `503 provider_unavailable` (fail-closed)
- **AND** запись в БД не выполняется