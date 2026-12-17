"""Middleware ex-service: чистый ASGI, по одному классу на файл.

Правило (docs/draft.md §6.5, instructions/architecture.md): pure-ASGI middleware
(не BaseHTTPMiddleware), каталог core/middleware/, регистрация через
app.add_middleware(...) в main.py. Публичный API пакета — реэкспорт классов
здесь: from app.core.middleware import RequestIdMiddleware, IpBlockMiddleware.
"""

from app.core.middleware.ip_block import IpBlockMiddleware
from app.core.middleware.request_id import RequestIdMiddleware

__all__ = ["IpBlockMiddleware", "RequestIdMiddleware"]
