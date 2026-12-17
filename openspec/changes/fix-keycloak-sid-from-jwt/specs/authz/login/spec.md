# Spec Delta

## MODIFIED Requirements

### Requirement: Формат ответа с токенами

При успешной проверке учёток ответ MUST содержать токены, выданные IdP, без изменений: `access_token` (string), `token_type` (string, `Bearer`), `expires_in` (integer, секунд), `refresh_token` (string или null). Контракт IdP (`KeycloakTokens`) MUST содержать `sid` (string или null) — claim `sid` из access_token (IdP-сессия); `sid` клиенту НЕ возвращается.

#### Scenario: Токены из IdP возвращаются как есть

- **GIVEN** IdP вернул набор токенов с `expires_in = 300`
- **WHEN** вход выполнен успешно
- **THEN** ответ содержит те же значения `access_token`, `token_type`, `expires_in`, `refresh_token`, что вернул IdP
- **AND** ответ НЕ содержит `sid` (sid нужен только внутреннему потребителю — registration)