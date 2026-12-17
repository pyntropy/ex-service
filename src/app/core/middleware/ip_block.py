"""IpBlockMiddleware: транспортная проверка блокировки IP перед публичными ручками.

Pure-ASGI middleware (не BaseHTTPMiddleware — см. docs/draft.md §6.5):
извлекает IP из запроса (X-Forwarded-For / request.client.host), вызывает
RateLimitPublicApiProtocol.is_blocked("ip", ip), если Err(IpBlocked) → 429,
если Err(ProviderUnavailable) → 503 (fail-closed). Middleware не знает про
бизнес-логику (операции, пороги, окна) — только про блокировку IP.

Список публичных ручек: PUBLIC_PATHS (константы в коде, D-3).
"""

import json

import structlog
from app.core.registry import module_registry
from app.modules.rate_limit.errors import IpBlocked, ProviderUnavailable
from app.modules.rate_limit.public_api import RateLimitPublicApiProtocol
from starlette.types import ASGIApp, Receive, Scope, Send

logger = structlog.get_logger()

# Список публичных ручек, для которых проверяется блокировка IP (D-3).
# Паттерны: префиксы path (например, /api/v1/pre-auth/ покрывает все ручки регистрации).
PUBLIC_PATHS: list[str] = [
    "/api/v1/pre-auth/",  # Регистрация (шаги 1, 3)
    "/api/v1/authz/",  # Вход (шаг 1)
]


class IpBlockMiddleware:
    """Pure-ASGI middleware: проверка блокировки IP перед публичными ручками.

    На каждый запрос к публичной ручке: извлекает IP → вызывает
    RateLimitPublicApiProtocol.is_blocked("ip", ip) → если Err(IpBlocked) → 429,
    если Err(ProviderUnavailable) → 503 (fail-closed), иначе пропускает запрос.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Сохраняет downstream-приложение.

        Аргументы:
            app: ASGI-приложение, обрамляемое middleware.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Обрабатывает запрос: проверка блокировки IP перед публичными ручками.

        Аргументы:
            scope: ASGI-scope запроса.
            receive: ASGI-receive.
            send: ASGI-send.
        """
        # Только HTTP-запросы.
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        # Проверяем, входит ли path в список публичных ручек.
        if not self._is_public_path(path):
            await self.app(scope, receive, send)
            return

        # Извлекаем IP.
        ip = self._extract_ip(scope)
        if ip is None:
            # IP не извлечён — пропускаем без проверки (не блокируем легитимных пользователей).
            await self.app(scope, receive, send)
            return

        # Получаем контракт rate_limit из ModuleRegistry.
        rate_limit = module_registry.resolve(RateLimitPublicApiProtocol)

        # Проверяем блокировку.
        result = await rate_limit.is_blocked("ip", ip)

        if result.is_ok and result.value:
            # IP заблокирован → 429.
            logger.warning("ip_blocked", ip=ip, path=path)
            await self._send_error(
                send, 429, "ip_blocked", "Доступ с вашего IP временно заблокирован"
            )
            return

        if result.is_err and isinstance(result.error, ProviderUnavailable):
            # Valkey недоступен → 503 (fail-closed).
            logger.error("rate_limit_provider_unavailable", ip=ip, path=path)
            await self._send_error(
                send,
                503,
                "rate_limit_provider_unavailable",
                "Сервис ограничения скорости временно недоступен",
            )
            return

        if result.is_err and isinstance(result.error, IpBlocked):
            # IP заблокирован (дополнительная проверка) → 429.
            logger.warning("ip_blocked", ip=ip, path=path)
            await self._send_error(
                send, 429, "ip_blocked", "Доступ с вашего IP временно заблокирован"
            )
            return

        # IP не заблокирован → пропускаем запрос.
        await self.app(scope, receive, send)

    def _is_public_path(self, path: str) -> bool:
        """Проверяет, входит ли path в список публичных ручек.

        Аргументы:
            path: путь запроса.

        Возвращает:
            bool: True если path входит в PUBLIC_PATHS.
        """
        return any(path.startswith(prefix) for prefix in PUBLIC_PATHS)

    def _extract_ip(self, scope: Scope) -> str | None:
        """Извлекает IP из запроса: X-Forwarded-For → request.client.host.

        Аргументы:
            scope: ASGI-scope запроса.

        Возвращает:
            str | None: IP-адрес или None, если IP не извлечён.
        """
        # Сначала X-Forwarded-For (первый IP в списке).
        for key, value in scope.get("headers", []):
            if key == b"x-forwarded-for":
                xff = value.decode("utf-8", errors="replace")
                # X-Forwarded-For: "client, proxy1, proxy2" — берём первый IP.
                first_ip = xff.split(",")[0].strip()
                if first_ip:
                    return first_ip

        # Затем request.client.host.
        client = scope.get("client")
        if client is not None:
            host = client[0]  # (host, port)
            if host:
                return host

        # IP не извлечён.
        return None

    async def _send_error(self, send: Send, status_code: int, code: str, message: str) -> None:
        """Отправляет HTTP-ответ с ошибкой (RFC 7807).

        Аргументы:
            send: ASGI-send.
            status_code: HTTP-статус.
            code: код ошибки.
            message: сообщение об ошибке.
        """
        body = json.dumps({"error": {"code": code, "message": message}}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": status_code,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
