"""Валидация JWT Keycloak и привязка user_id/session_id к логам (core/security).

Dependency `get_current_user`: извлечение Bearer-токена, валидация JWT
(подпись RS256, exp, aud, iss через jose), извлечение claim sub (user_id)
и sid (session_id), bind_contextvars для логирования.

JWKS (публичные ключи Keycloak) получаются через Well-known endpoint
(openid-configuration → jwks_uri) и кэшируются в памяти (TTL 5 мин).

Правило 5 (architecture.md): ожидаемые ошибки — Err(...), не raise.
"""

import time
from dataclasses import dataclass

import httpx
import structlog
from app.core.config import Settings
from app.core.result import Err, Ok, Result
from jose import JWTError, jwt

logger = structlog.get_logger()

# --- Ошибки валидации (Err-формат, правило 5) ---


class SecurityError(Exception):
    """Базовая ошибка валидации JWT."""

    code: str = "security_error"
    message: str = "Ошибка авторизации"


class TokenExpired(SecurityError):
    """JWT просрочен (exp в прошлом)."""

    code = "token_expired"
    message = "Срок действия токена истёк"


class InvalidToken(SecurityError):
    """JWT невалиден (подпись, структура, kid)."""

    code = "invalid_token"
    message = "Невалидный токен"


class InvalidAudience(SecurityError):
    """JWT audience не совпадает с client_id ex-service."""

    code = "invalid_audience"
    message = "Неверный audience токена"


class InvalidIssuer(SecurityError):
    """JWT issuer не совпадает с realm ex-service."""

    code = "invalid_issuer"
    message = "Неверный issuer токена"


# --- CurrentUser: результат успешной валидации ---


@dataclass(frozen=True)
class CurrentUser:
    """Аутентифицированный пользователь: user_id (sub) и session_id (sid)."""

    user_id: str
    session_id: str


# --- JWKS cache (design D-2, D-3) ---

JWKS_TTL_SECONDS = 300  # 5 минут


@dataclass
class _JwksCache:
    """Кэш публичных ключей JWKS с TTL (design D-3)."""

    keys: dict[str, dict]
    fetched_at: float


class KeycloakJwtValidator:
    """Валидатор JWT Keycloak: JWKS + подпись + claims (design D-1…D-4)."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """Сохраняет настройки и создаёт HTTP-клиент (если не передан).

        Аргументы:
            settings: настройки приложения (kc_url, kc_realm, kc_client_id).
            client: готовый httpx-клиент (для тестов через httpx.MockTransport).
        """
        self._settings = settings
        self._client = client or httpx.AsyncClient(timeout=5.0)
        self._jwks_cache: _JwksCache | None = None

    @property
    def _issuer(self) -> str:
        """Issuer: URL realm Keycloak (iss в JWT)."""
        return f"{self._settings.kc_url.rstrip('/')}/realms/{self._settings.kc_realm}"

    @property
    def _audience(self) -> str:
        """Audience: client_id ex-service (aud в JWT)."""
        return self._settings.kc_client_id

    async def _get_jwks_uri(self) -> str:
        """Получает jwks_uri из Well-known endpoint (design D-2).

        Возвращает:
            str: URL JWKS.

        Raises:
            SecurityError: если Well-known endpoint недоступен или не содержит jwks_uri.
        """
        well_known_url = (
            f"{self._settings.kc_url.rstrip('/')}"
            f"/realms/{self._settings.kc_realm}"
            "/.well-known/openid-configuration"
        )
        try:
            response = await self._client.get(well_known_url)
            response.raise_for_status()
            config = response.json()
            jwks_uri = config.get("jwks_uri")
            if not jwks_uri:
                raise SecurityError()
            return jwks_uri
        except (httpx.HTTPError, KeyError) as e:
            logger.warning("jwks_uri_fetch_failed", error=str(e))
            raise SecurityError() from e

    async def _get_jwks(self, force_refresh: bool = False) -> dict[str, dict]:
        """Получает JWKS (публичные ключи) с кэшем TTL 5 мин (design D-3).

        Аргументы:
            force_refresh: принудительно обновить кэш (при ошибке подписи — key rotation).

        Возвращает:
            dict[str, dict]: словарь {kid: public_key_pem}.

        Raises:
            SecurityError: если JWKS недоступен.
        """
        now = time.time()
        if (
            not force_refresh
            and self._jwks_cache
            and (now - self._jwks_cache.fetched_at) < JWKS_TTL_SECONDS
        ):
            return self._jwks_cache.keys

        try:
            jwks_uri = await self._get_jwks_uri()
            response = await self._client.get(jwks_uri)
            response.raise_for_status()
            jwks_data = response.json()

            # Извлекаем публичные ключи (RS256)
            keys = {}
            for key in jwks_data.get("keys", []):
                kid = key.get("kid")
                if kid and key.get("kty") == "RSA":
                    # Конвертируем JWK в PEM (python-jose делает это автоматически)
                    keys[kid] = key

            self._jwks_cache = _JwksCache(keys=keys, fetched_at=now)
            return keys
        except (httpx.HTTPError, SecurityError) as e:
            logger.warning("jwks_fetch_failed", error=str(e))
            raise SecurityError() from e

    async def validate_token(self, token: str) -> Result[CurrentUser, SecurityError]:
        """Валидирует JWT-токен Keycloak (design D-4).

        Аргументы:
            token: JWT-токен из заголовка Authorization: Bearer <token>.

        Возвращает:
            Result[CurrentUser, SecurityError]: Ok(CurrentUser) при успехе,
                Err(SecurityError) при ошибке валидации.
        """
        try:
            # Получаем kid из заголовка токена (без верификации подписи)
            headers = jwt.get_unverified_header(token)
            kid = headers.get("kid")
            if not kid:
                return Err(InvalidToken())

            # Получаем JWKS (с кэшем)
            try:
                jwks_keys = await self._get_jwks()
            except SecurityError:
                return Err(SecurityError())  # ProviderUnavailable

            # Ищем ключ по kid
            jwk = jwks_keys.get(kid)
            if not jwk:
                # Key rotation: принудительно обновляем JWKS
                try:
                    jwks_keys = await self._get_jwks(force_refresh=True)
                    jwk = jwks_keys.get(kid)
                except SecurityError:
                    return Err(SecurityError())
                if not jwk:
                    return Err(InvalidToken())

            # Валидируем токен (подпись RS256, exp, aud, iss)
            claims = jwt.decode(
                token,
                jwk,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                options={"verify_exp": True, "verify_aud": True, "verify_iss": True},
            )

            # Извлекаем user_id (sub) и session_id (sid)
            user_id = claims.get("sub")
            session_id = claims.get("sid")
            if not user_id or not session_id:
                return Err(InvalidToken())

            return Ok(CurrentUser(user_id=user_id, session_id=session_id))

        except JWTError as e:
            error_str = str(e).lower()
            if "expired" in error_str or "signature" in error_str:
                return Err(TokenExpired() if "expired" in error_str else InvalidToken())
            if "audience" in error_str:
                return Err(InvalidAudience())
            if "issuer" in error_str:
                return Err(InvalidIssuer())
            return Err(InvalidToken())
        except Exception as e:
            logger.error("token_validation_error", error=str(e))
            return Err(InvalidToken())


async def get_current_user(
    token: str,
    validator: KeycloakJwtValidator,
) -> Result[CurrentUser, SecurityError]:
    """Dependency FastAPI: валидация JWT и привязка user_id/session_id к логам.

    Аргументы:
        token: JWT-токен из заголовка Authorization: Bearer <token>.
        validator: валидатор JWT (инжектится через Depends).

    Возвращает:
        Result[CurrentUser, SecurityError]: Ok(CurrentUser) при успехе
            (user_id/session_id привязаны к логам через bind_contextvars),
            Err(SecurityError) при ошибке валидации.
    """
    result = await validator.validate_token(token)

    if result.is_ok:
        user = result.value
        # Привязка user_id/session_id к логам (design D-5)
        structlog.contextvars.bind_contextvars(
            user_id=user.user_id,
            session_id=user.session_id,
        )
        return result

    return result
