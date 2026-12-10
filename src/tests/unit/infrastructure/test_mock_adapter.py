"""Unit-тесты MockKeycloakAdapter: фиксированный профиль учёток (D-3)."""

import asyncio

from app.infrastructure.keycloak.mock_adapter import (
    MOCK_LOGIN,
    MOCK_PASSWORD,
    MOCK_TOKENS,
    MockKeycloakAdapter,
)
from app.modules.authz.errors import InvalidCredentials


def test_mock_valid_profile() -> None:
    """Валидный профиль → Ok с фиксированными токенами."""
    adapter = MockKeycloakAdapter()
    result = asyncio.run(adapter.authenticate(MOCK_LOGIN, MOCK_PASSWORD))
    assert result.is_ok
    assert result.value == MOCK_TOKENS


def test_mock_invalid_password() -> None:
    """Неверный пароль → Err(InvalidCredentials)."""
    adapter = MockKeycloakAdapter()
    result = asyncio.run(adapter.authenticate(MOCK_LOGIN, "wrong-password"))
    assert result.is_err
    assert isinstance(result.error, InvalidCredentials)


def test_mock_unknown_login() -> None:
    """Неизвестный логин → Err(InvalidCredentials) (без различий с паролем)."""
    adapter = MockKeycloakAdapter()
    result = asyncio.run(adapter.authenticate("nobody", MOCK_PASSWORD))
    assert result.is_err
    assert isinstance(result.error, InvalidCredentials)
