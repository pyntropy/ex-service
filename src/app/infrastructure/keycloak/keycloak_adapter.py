"""Боевой адаптер Keycloak: проверка учёток через password grant (D-3).

Реализует KeycloakPort; выбирается в composition root по AUTH_PROVIDER
(правило 7: развилка по адаптеру только в main.py). Token endpoint:
POST {KC_URL}/realms/{KC_REALM}/protocol/openid-connect/token.
sid извлекается из claim `sid` в access_token (без проверки подписи —
access_token получен от Keycloak по TLS, sid нужен для связи сессий,
а не для аутентификации).
"""

import httpx
import jwt
import structlog
from app.core.config import Settings
from app.core.result import Err, Ok, Result
from app.modules.authz.errors import AuthzError, InvalidCredentials, ProviderUnavailable
from app.modules.authz.ports import KeycloakTokens

logger = structlog.get_logger()

DEFAULT_TIMEOUT_SECONDS = 5.0


def _extract_sid(access_token: str) -> str | None:
    """Извлекает claim `sid` из JWT access_token.

    Подпись не проверяется (verify_signature=False): access_token получен
    от Keycloak по TLS, sid нужен для связи с IdP-сессией, а не для
    аутентификации. Некорректный JWT или отсутствие claim → None.

    Args:
        access_token: JWT access_token от Keycloak (password grant).

    Returns:
        Значение claim `sid` (string) или None, если claim отсутствует
        либо токен не декодируется.
    """
    try:
        claims = jwt.decode(access_token, options={"verify_signature": False})
    except jwt.PyJWTError:
        return None
    sid = claims.get("sid")
    return sid if isinstance(sid, str) else None


class KeycloakAdapter:
    """Реализация KeycloakPort через token endpoint Keycloak (password grant)."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """Сохраняет настройки подключения; клиент создаётся, если не передан.

        Args:
            settings: настройки приложения (KC_URL, KC_REALM, KC_CLIENT_ID,
                KC_CLIENT_SECRET).
            client: готовый httpx-клиент (для тестов через httpx.MockTransport).
        """
        self._settings = settings
        self._client = client or httpx.AsyncClient(timeout=DEFAULT_TIMEOUT_SECONDS)

    @property
    def _token_url(self) -> str:
        """URL token endpoint для настроенного realm."""
        return (
            f"{self._settings.kc_url.rstrip('/')}"
            f"/realms/{self._settings.kc_realm}"
            "/protocol/openid-connect/token"
        )

    async def authenticate(self, login: str, password: str) -> Result[KeycloakTokens, AuthzError]:
        """Проверяет логин/пароль в Keycloak (grant_type=password).

        Args:
            login: логин пользователя.
            password: пароль пользователя.

        Returns:
            Ok(KeycloakTokens) при 200; Err(InvalidCredentials) при
            invalid_grant; Err(ProviderUnavailable) при сетевых ошибках,
            таймаутах, 5xx и иных 4xx (неверная конфигурация клиента/realm).
        """
        form = {
            "grant_type": "password",
            "client_id": self._settings.kc_client_id,
            "username": login,
            "password": password,
        }
        if self._settings.kc_client_secret is not None:
            form["client_secret"] = self._settings.kc_client_secret.get_secret_value()

        try:
            response = await self._client.post(self._token_url, data=form)
        except httpx.HTTPError:
            # Сетевая ошибка или таймаут: IdP недоступен — ожидаемая ошибка (Err).
            logger.warning("keycloak_unreachable", realm=self._settings.kc_realm)
            return Err(ProviderUnavailable())

        if response.status_code == 200:
            payload = response.json()
            return Ok(
                KeycloakTokens(
                    access_token=payload["access_token"],
                    token_type=payload.get("token_type", "Bearer"),
                    expires_in=payload["expires_in"],
                    refresh_token=payload.get("refresh_token"),
                    sid=_extract_sid(payload["access_token"]),
                )
            )

        if response.status_code in (400, 401):
            try:
                error_code = response.json().get("error", "")
            except ValueError:
                error_code = ""
            if error_code == "invalid_grant":
                # Учётные данные отклонены IdP — ожидаемая ошибка (правило 5).
                return Err(InvalidCredentials())
            # Иной 4xx: клиент/realm настроены неверно — для сервиса это
            # «недоступность» провайдера, а не вина пользователя.
            logger.warning("keycloak_rejected", status=response.status_code, error=error_code)
            return Err(ProviderUnavailable())

        logger.warning("keycloak_unexpected_status", status=response.status_code)
        return Err(ProviderUnavailable())

    async def aclose(self) -> None:
        """Закрывает HTTP-клиент (вызывается composition root при остановке)."""
        await self._client.aclose()
