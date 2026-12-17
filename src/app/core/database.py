"""База данных ex-service: AsyncSession, connection pool, Base для моделей.

См. instructions/architecture.md — core/database.py: AsyncSession, connection pool.
"""

from app.core.config import Settings
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Базовый класс для所有 ORM-моделей ex-service."""


def create_engine(settings: Settings) -> object:
    """Создаёт async engine из настроек.

    Args:
        settings: настройки приложения (ex_db_url).

    Returns:
        AsyncEngine: async engine для подключения к Postgres.
    """
    return create_async_engine(
        settings.ex_db_url.get_secret_value(),
        echo=False,
        pool_pre_ping=True,
    )
