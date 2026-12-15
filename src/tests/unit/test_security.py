"""Unit-тесты валидации JWT Keycloak (core/security).

Mock-ключи (RSA-пара генерируется в тестах), подписанный токен,
httpx.MockTransport для Well-known endpoint и JWKS.
"""

import base64
import json
import time

import httpx
import pytest
import structlog
from app.core.config import Settings
from app.core.logger import configure_logging
from app.core.security import (
    CurrentUser,
    InvalidAudience,
    InvalidIssuer,
    InvalidToken,
    KeycloakJwtValidator,
    TokenExpired,
    get_current_user,
)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt
from pydantic import SecretStr


def _generate_rsa_keypair() -> tuple[rsa.RSAPrivateKey, dict]:
    """Генерирует RSA-пару для тестов (приватный + публичный JWK).

    Возвращает:
        tuple[rsa.RSAPrivateKey, dict]: (private_key, public_jwk).
    """
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    # Конвертируем публичный ключ в JWK-формат
    public_numbers = public_key.public_numbers()

    # JWK требует base64url-encoded modulus и exponent
    def _b64url(n: int, length: int) -> str:
        b = n.to_bytes(length, "big")
        return base64.urlsafe_b64encode(b).decode().rstrip("=")

    jwk = {
        "kty": "RSA",
        "kid": "test-key-1",
        "use": "sig",
        "alg": "RS256",
        "n": _b64url(public_numbers.n, 256),
        "e": _b64url(public_numbers.e, 3),
    }
    return private_key, jwk


def _settings() -> Settings:
    """Собирает Settings для тестов."""
    return Settings(
        ex_db_url=SecretStr("postgresql+asyncpg://ex:ex@localhost:15432/ex"),
        valkey_url=SecretStr("redis://:ex@localhost:16379/0"),
        app_env="dev",
        log_format="json",
        kc_url="http://localhost:18080",
        kc_realm="ex-bank",
        kc_client_id="ex-service",
    )


def _create_token(
    private_key: rsa.RSAPrivateKey,
    *,
    sub: str = "user-123",
    sid: str = "session-456",
    aud: str = "ex-service",
    iss: str = "http://localhost:18080/realms/ex-bank",
    exp: int | None = None,
    kid: str = "test-key-1",
) -> str:
    """Создаёт подписанный JWT для тестов.

    Аргументы:
        private_key: приватный ключ RSA.
        sub: claim user_id.
        sid: claim session_id.
        aud: audience.
        iss: issuer.
        exp: expiry (unix timestamp), по умолчанию +5 мин.
        kid: key ID в заголовке.

    Возвращает:
        str: JWT-токен.
    """
    now = int(time.time())
    payload = {
        "sub": sub,
        "sid": sid,
        "aud": aud,
        "iss": iss,
        "iat": now,
        "exp": exp if exp is not None else now + 300,
    }
    headers = {"kid": kid, "alg": "RS256"}
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return jwt.encode(payload, pem, algorithm="RS256", headers=headers)


def _mock_transport(jwks: dict, well_known: dict | None = None) -> httpx.MockTransport:
    """Создаёт httpx.MockTransport для Well-known endpoint и JWKS.

    Аргументы:
        jwks: JWKS-ответ ({"keys": [...]}).
        well_known: Well-known endpoint ответ, по умолчанию стандартный.

    Возвращает:
        httpx.MockTransport: мок-транспорт.
    """
    if well_known is None:
        well_known = {
            "jwks_uri": "http://localhost:18080/realms/ex-bank/certs",
        }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if ".well-known/openid-configuration" in url:
            return httpx.Response(200, json=well_known)
        if "/certs" in url:
            return httpx.Response(200, json=jwks)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


class TestJwtValidation:
    """Тесты валидации JWT: успех, expired, неверная подпись, aud/iss."""

    @pytest.mark.anyio
    async def test_valid_token_success(self) -> None:
        """Валидный токен: Ok(CurrentUser), user_id/session_id извлечены."""
        private_key, jwk = _generate_rsa_keypair()
        token = _create_token(private_key)
        jwks = {"keys": [jwk]}

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        result = await validator.validate_token(token)

        assert result.is_ok
        user = result.value
        assert isinstance(user, CurrentUser)
        assert user.user_id == "user-123"
        assert user.session_id == "session-456"

    @pytest.mark.anyio
    async def test_expired_token(self) -> None:
        """Просроченный токен: Err(TokenExpired)."""
        private_key, jwk = _generate_rsa_keypair()
        token = _create_token(private_key, exp=int(time.time()) - 60)  # истёк 1 мин назад
        jwks = {"keys": [jwk]}

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        result = await validator.validate_token(token)

        assert result.is_err
        assert isinstance(result.error, TokenExpired)

    @pytest.mark.anyio
    async def test_invalid_signature(self) -> None:
        """Неверная подпись: Err(InvalidToken)."""
        _, jwk = _generate_rsa_keypair()
        # Подписываем другим ключом
        other_key, _ = _generate_rsa_keypair()
        token = _create_token(other_key)
        jwks = {"keys": [jwk]}  # в JWKS — другой ключ

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        result = await validator.validate_token(token)

        assert result.is_err
        assert isinstance(result.error, InvalidToken)

    @pytest.mark.anyio
    async def test_invalid_audience(self) -> None:
        """Неверный aud: Err(InvalidAudience)."""
        private_key, jwk = _generate_rsa_keypair()
        token = _create_token(private_key, aud="wrong-audience")
        jwks = {"keys": [jwk]}

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        result = await validator.validate_token(token)

        assert result.is_err
        assert isinstance(result.error, InvalidAudience)

    @pytest.mark.anyio
    async def test_invalid_issuer(self) -> None:
        """Неверный iss: Err(InvalidIssuer)."""
        private_key, jwk = _generate_rsa_keypair()
        token = _create_token(private_key, iss="http://wrong-issuer/realms/wrong")
        jwks = {"keys": [jwk]}

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        result = await validator.validate_token(token)

        assert result.is_err
        assert isinstance(result.error, InvalidIssuer)

    @pytest.mark.anyio
    async def test_missing_kid_refreshes_jwks(self) -> None:
        """Токен с kid, которого нет в кэше: JWKS обновляется (key rotation)."""
        private_key, jwk = _generate_rsa_keypair()
        jwk["kid"] = "rotated-key"  # kid в JWKS совпадает с kid в токене
        token = _create_token(private_key, kid="rotated-key")

        # Первый вызов: JWKS со старым ключом
        old_jwk = _generate_rsa_keypair()[1]
        old_jwk["kid"] = "old-key"

        settings = _settings()
        call_count = {"n": 0}

        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if ".well-known/openid-configuration" in url:
                return httpx.Response(200, json={"jwks_uri": "http://localhost:18080/realms/ex-bank/certs"})
            if "/certs" in url:
                call_count["n"] += 1
                # Первый вызов — старый ключ, второй (force_refresh) — новый
                if call_count["n"] == 1:
                    return httpx.Response(200, json={"keys": [old_jwk]})
                return httpx.Response(200, json={"keys": [jwk]})
            return httpx.Response(404)

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        validator = KeycloakJwtValidator(settings, client)

        result = await validator.validate_token(token)

        assert result.is_ok
        # JWKS запрошен дважды: первый раз — нет kid, второй — force_refresh
        assert call_count["n"] == 2


class TestContextBinding:
    """Тесты привязки user_id/session_id к логам и протечки контекста."""

    @pytest.mark.anyio
    async def test_user_id_bound_after_validation(self, capsys, monkeypatch, tmp_path) -> None:
        """После валидации JWT событие содержит user_id/session_id."""
        monkeypatch.chdir(tmp_path)
        configure_logging(_settings())  # настраивает JSON-рендерер

        private_key, jwk = _generate_rsa_keypair()
        token = _create_token(private_key, sub="user-789", sid="session-012")
        jwks = {"keys": [jwk]}

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        structlog.contextvars.clear_contextvars()
        result = await get_current_user(token, validator)

        assert result.is_ok

        # Эмитим событие — оно должно содержать user_id/session_id
        logger = structlog.get_logger()
        logger.info("test_event", key="value")

        captured = capsys.readouterr()
        event = next(
            json.loads(line)
            for line in captured.out.splitlines()
            if "test_event" in line
        )
        assert event["user_id"] == "user-789"
        assert event["session_id"] == "session-012"

    @pytest.mark.anyio
    async def test_public_request_no_user_id(self, capsys, monkeypatch, tmp_path) -> None:
        """Публичный запрос (без JWT) — событие без user_id."""
        monkeypatch.chdir(tmp_path)
        configure_logging(_settings())

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport({"keys": []}))
        KeycloakJwtValidator(settings, client)

        structlog.contextvars.clear_contextvars()
        # Эмитим событие без валидации JWT
        logger = structlog.get_logger()
        logger.info("public_event", key="value")

        captured = capsys.readouterr()
        event = next(
            json.loads(line)
            for line in captured.out.splitlines()
            if "public_event" in line
        )
        assert "user_id" not in event

    @pytest.mark.anyio
    async def test_context_not_leaked_between_requests(self, capsys, monkeypatch, tmp_path) -> None:
        """Контекст не протекает между запросами (RequestIdMiddleware сбрасывает)."""
        monkeypatch.chdir(tmp_path)
        configure_logging(_settings())

        private_key, jwk = _generate_rsa_keypair()
        token = _create_token(private_key, sub="user-auth", sid="session-auth")
        jwks = {"keys": [jwk]}

        settings = _settings()
        client = httpx.AsyncClient(transport=_mock_transport(jwks))
        validator = KeycloakJwtValidator(settings, client)

        # Первый запрос: авторизованный
        structlog.contextvars.clear_contextvars()
        result1 = await get_current_user(token, validator)
        assert result1.is_ok

        # Второй запрос: имитируем сброс контекста (как RequestIdMiddleware)
        structlog.contextvars.clear_contextvars()
        logger = structlog.get_logger()
        logger.info("second_request_event", key="value")

        captured = capsys.readouterr()
        event = next(
            json.loads(line)
            for line in captured.out.splitlines()
            if "second_request_event" in line
        )
        assert "user_id" not in event  # контекст сброшен