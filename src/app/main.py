"""Точка входа FastAPI-сервиса Ex-bank.

Сборка приложения: создание `FastAPI`, подключение маршрутов модулей
(впоследствии — через `discover_modules()`), глобальные exception handlers.
Логирование: configure_logging в lifespan + RequestIdMiddleware (LOG-01/02/03).
Локальный запуск: `uv run uvicorn app.main:app` (из каталога `src/`).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from app.core.config import get_settings
from app.core.logger import RequestIdMiddleware, configure_logging
from fastapi import FastAPI, Request

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Жизненный цикл приложения: конфиг (fail-fast) и настройка логирования.

    Аргументы:
        app: экземпляр FastAPI.

    Yields:
        AsyncIterator[None]: управление после инициализации.
    """
    settings = get_settings()
    configure_logging(settings)
    logger.info("app_startup", env=settings.app_env, log_format=settings.log_format)
    yield
    logger.info("app_shutdown")


app = FastAPI(
    title="Ex-bank service",
    description="Backend личного кабинета Ex-bank (документооборот по продуктам банка).",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(RequestIdMiddleware)


@app.get("/api/v1/health", tags=["system"])
async def health(request: Request) -> dict[str, str]:
    """Пробный эндпоинт живости сервиса.

    Аргументы:
        request: входящий запрос (для логирования request_id).

    Возвращает:
        dict: {"status": "ok"} — сервис жив.
    """
    logger.info("health_check", path=str(request.url.path))
    return {"status": "ok"}
