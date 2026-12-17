"""Unit-тесты KeycloakAdapter через httpx.MockTransport (без сети, D-3)."""

import asyncio
from urllib.parse import parse_qsl

import httpx
from app.core.config import Settings
from app.infrastructure.keycloak.keycloak_adapter import KeycloakAdapter
from app.modules.authz.errors import InvalidCredentials, ProviderUnavailable

TOKENS_JSON = {
    "access_token": "kc-access",
    "expires_in": 300,
    "refresh_token": "kc-refresh",
    "token_type": "Bearer",
}

# JWT с claim sid (для тестов извлечения sid; подпись не проверяется).
_JWT_WITH_SID = (
    "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0."
    "eyJzdWIiOiJ1c2VyLTEiLCJzaWQiOiIxMjM0NTY3OC1hYmNkLTExZTktODkwMS0xMjM0NTY3ODkwMTIifQ."
    ""
)
_JWT_WITHOUT_SID = "eyJhbGciOiJub25lIiwidHlwIjoiSldUIn0.eyJzdWIiOiJ1c2VyLTEifQ."


def _settings() -> Settings:
    """Settings с дефолтами KC_* (обязательные env выставляет conftest)."""
    return Settings(_env_file=None)


def _adapter(handler) -> KeycloakAdapter:
    """Адаптер с MockTransport: без сети, клиент создаётся тестом."""
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return KeycloakAdapter(_settings(), client=client)


def test_authenticate_success() -> None:
    """200 → Ok(KeycloakTokens) со значениями из ответа Keycloak."""
    adapter = _adapter(lambda request: httpx.Response(200, json=TOKENS_JSON))
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_ok
    tokens = result.value
    assert tokens.access_token == "kc-access"
    assert tokens.token_type == "Bearer"
    assert tokens.expires_in == 300
    assert tokens.refresh_token == "kc-refresh"


def test_authenticate_extracts_sid_from_jwt() -> None:
    """sid извлекается из claim `sid` в access_token (JWT)."""
    payload = {**TOKENS_JSON, "access_token": _JWT_WITH_SID}
    adapter = _adapter(lambda request: httpx.Response(200, json=payload))
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_ok
    assert result.value.sid == "12345678-abcd-11e9-8901-123456789012"


def test_authenticate_sid_missing_returns_none() -> None:
    """JWT без claim sid → tokens.sid = None (Use Case обработает fail-closed)."""
    payload = {**TOKENS_JSON, "access_token": _JWT_WITHOUT_SID}
    adapter = _adapter(lambda request: httpx.Response(200, json=payload))
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_ok
    assert result.value.sid is None


def test_authenticate_invalid_jwt_sid_none() -> None:
    """Некорректный JWT → tokens.sid = None (защита от мусора в claim)."""
    payload = {**TOKENS_JSON, "access_token": "not-a-jwt"}
    adapter = _adapter(lambda request: httpx.Response(200, json=payload))
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_ok
    assert result.value.sid is None


def test_authenticate_sends_password_grant_form() -> None:
    """Запрос: password grant на token endpoint realm; secret не передаётся."""
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["form"] = dict(parse_qsl(request.content.decode()))
        return httpx.Response(200, json=TOKENS_JSON)

    adapter = _adapter(handler)
    asyncio.run(adapter.authenticate("user", "pass"))
    assert captured["url"] == "http://localhost:18080/realms/ex-bank/protocol/openid-connect/token"
    assert captured["form"]["grant_type"] == "password"
    assert captured["form"]["client_id"] == "ex-service"
    assert captured["form"]["username"] == "user"
    assert captured["form"]["password"] == "pass"
    assert "client_secret" not in captured["form"]


def test_authenticate_invalid_grant() -> None:
    """400 invalid_grant → Err(InvalidCredentials)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "invalid_grant"})

    adapter = _adapter(handler)
    result = asyncio.run(adapter.authenticate("user", "bad"))
    assert result.is_err
    assert isinstance(result.error, InvalidCredentials)


def test_authenticate_timeout() -> None:
    """Таймаут соединения → Err(ProviderUnavailable)."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    adapter = _adapter(handler)
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_err
    assert isinstance(result.error, ProviderUnavailable)


def test_authenticate_server_error() -> None:
    """500 → Err(ProviderUnavailable)."""
    adapter = _adapter(lambda request: httpx.Response(500))
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_err
    assert isinstance(result.error, ProviderUnavailable)


def test_authenticate_other_4xx() -> None:
    """400 без invalid_grant (неверная конфигурация) → Err(ProviderUnavailable)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": "unauthorized_client"})

    adapter = _adapter(handler)
    result = asyncio.run(adapter.authenticate("user", "pass"))
    assert result.is_err
    assert isinstance(result.error, ProviderUnavailable)
