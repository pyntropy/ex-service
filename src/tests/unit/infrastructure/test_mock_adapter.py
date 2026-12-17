"""Unit-тесты MockKeycloakAdapter: любой профиль → Ok (D-3).

Mock принимает любые учётные данные: registration/profile вызывает password
grant сразу после создания пользователя, поэтому mock не проверяет профиль
(в отличие от боевого KeycloakAdapter, который сверяет с IdP).
"""

import asyncio

from app.infrastructure.keycloak.mock_adapter import MOCK_TOKENS, MockKeycloakAdapter


def test_mock_valid_profile() -> None:
    """Любой логин/пароль → Ok с фиксированными токенами (включая sid)."""
    adapter = MockKeycloakAdapter()
    result = asyncio.run(adapter.authenticate("testuser", "testpassword"))
    assert result.is_ok
    assert result.value == MOCK_TOKENS
    # sid — фиксированный тестовый UUID (для связи auth_sessions с IdP-сессией).
    assert result.value.sid == "11111111-1111-1111-1111-111111111111"


def test_mock_unknown_login() -> None:
    """Неизвестный логин → Ok (mock принимает любые учётные данные)."""
    adapter = MockKeycloakAdapter()
    result = asyncio.run(adapter.authenticate("nobody", "anypassword"))
    assert result.is_ok
    assert result.value == MOCK_TOKENS


def test_mock_invalid_password() -> None:
    """Неверный пароль → Ok (mock принимает любые учётные данные)."""
    adapter = MockKeycloakAdapter()
    result = asyncio.run(adapter.authenticate("testuser", "wrong-password"))
    assert result.is_ok
    assert result.value == MOCK_TOKENS
