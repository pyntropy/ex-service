"""Окружение миграций Alembic для ex-service.

DSN берётся из app.core.config.get_settings() — единый источник конфига (D-10);
в alembic.ini sqlalchemy.url пустой. Async-вариант: SQLAlchemy 2.0 async
(asyncpg), миграции выполняются через connection.run_sync.

Модели (DeclarativeBase) появятся в subsequent фазах — target_metadata
пока None, autogenerate не используется.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

# Конфиг alembic из alembic.ini (логирование); DSN — из настроек приложения.
config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Метаданные моделей появятся с первыми модулями; пока — пустая схема.
target_metadata = None


def run_migrations_offline() -> None:
    """Запуск миграций в offline-режиме (генерация SQL без подключения к БД).

    Url берётся из настроек приложения (get_settings().ex_db_url).
    """
    url = get_settings().ex_db_url.get_secret_value()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Выполнение миграций внутри синхронного соединения (run_sync-контекст).

    Аргументы:
        connection: SyncConnection, предоставляемый run_sync.
    """
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Запуск миграций в online-режиме (async-движок + run_sync).

    Создаёт async engine с NullPool (одноразовое подключение для миграций)
    и выполняет do_run_migrations через connection.run_sync.
    """
    connectable = create_async_engine(
        get_settings().ex_db_url.get_secret_value(),
        poolclass=NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())