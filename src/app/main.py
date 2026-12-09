"""Точка входа FastAPI-сервиса Ex-bank.

Сборка приложения: создание `FastAPI`, подключение маршрутов модулей
(впоследствии — через `discover_modules()`), глобальные exception handlers.
Локальный запуск: `uv run uvicorn app.main:app` (из каталога `src/`).
"""

from fastapi import FastAPI

app = FastAPI(
    title="Ex-bank service",
    description="Backend личного кабинета Ex-bank (документооборот по продуктам банка).",
    version="0.1.0",
)


@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    """Пробный эндпоинт живости сервиса.

    Возвращает:
        dict: {"status": "ok"} — сервис жив.
    """
    return {"status": "ok"}
