"""RequestIdMiddleware: request-id трассировка запрос→лог→ответ (D-02).

Pure-ASGI middleware (не BaseHTTPMiddleware — см. docs/middleware/request-id.md):
на каждый запрос clear_contextvars → заголовок X-Request-ID клиента
(обрезанный до 128 символов) или uuid4 → bind_contextvars(request_id=...);
заголовок X-Request-ID добавляется в HTTP-ответ; после ответа логируется
событие http_request с method/path/status.
"""

import time
import uuid

import structlog
from app.core.config import get_settings
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# Путь health-эндпоинта: при HEALTH_CHECK=false запросы к нему не логируются
# (опросы живости не засоряют логи). Используется и в main.py для маршрута.
HEALTH_PATH = "/api/v1/health"


class RequestIdMiddleware:
    """Pure-ASGI middleware: request-id трассировка запрос→лог→ответ (D-02).

    На каждый запрос: clear_contextvars → заголовок X-Request-ID клиента
    (обрезанный до 128 символов) или uuid4 → bind_contextvars(request_id=...);
    заголовок X-Request-ID добавляется в HTTP-ответ; после ответа логируется
    событие http_request с method/path/status.
    """

    MAX_HEADER_LENGTH = 128

    def __init__(self, app: ASGIApp) -> None:
        """Сохраняет downstream-приложение.

        Аргументы:
            app: ASGI-приложение, обрамляемое middleware.
        """
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Обрабатывает запрос: request-id в contextvar и в заголовке ответа.

        Аргументы:
            scope: ASGI-scope запроса.
            receive: ASGI-receive.
            send: ASGI-send (обёрнут для перехвата http.response.start).
        """
        structlog.contextvars.clear_contextvars()
        request_id = self._extract_request_id(scope)
        structlog.contextvars.bind_contextvars(request_id=request_id)

        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode()))
                message["headers"] = headers
            await send(message)

        start = time.monotonic()
        await self.app(scope, receive, send_wrapper)
        duration_ms = round((time.monotonic() - start) * 1000, 2)

        # Health-эндпоинт не логируется при HEALTH_CHECK=false (опросы живости
        # не засоряют логи). request-id в ответ всё равно добавлен выше.
        if scope.get("path", "") == HEALTH_PATH and not get_settings().health_check:
            return

        structlog.get_logger().info(
            "http_request",
            method=scope.get("method", ""),
            path=scope.get("path", ""),
            status=status_code,
            duration_ms=duration_ms,
        )

    def _extract_request_id(self, scope: Scope) -> str:
        """Извлекает request-id из заголовка клиента или генерирует UUID.

        Аргументы:
            scope: ASGI-scope запроса.

        Возвращает:
            str: значение заголовка X-Request-ID (до 128 символов) или uuid4().hex.
        """
        for key, value in scope.get("headers", []):
            if key == b"x-request-id":
                raw = value.decode("utf-8", errors="replace")
                return raw[: self.MAX_HEADER_LENGTH]
        return uuid.uuid4().hex
