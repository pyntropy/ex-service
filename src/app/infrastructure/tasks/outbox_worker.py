"""Celery-приложение ex-service: outbox-воркер публикации доменных событий.

Transaction outbox (draft.md §4.4): фоновый воркер периодически забирает
unpublish-нутые записи из таблицы `outbox`, публикует события в event bus
и помечает их опубликованными. At-least-once: при падении публикации запись
остаётся unpublish-нутой и повторяется на следующем тике (подписчики идемпотентны).

Запуск (из каталога src/):
    uv run celery -A app.infrastructure.tasks.outbox_worker worker --beat
"""

import asyncio
from dataclasses import fields
from datetime import UTC, datetime
from typing import Any

import structlog
from app.core.config import get_settings
from app.core.event_bus import EventBus
from app.modules.registration.repository import OutboxRepository
from app.shared.events import UserRegisteredEvent
from celery import Celery
from celery.schedules import schedule
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

logger = structlog.get_logger()

EVENT_REGISTRY: dict[str, type] = {
    "UserRegisteredEvent": UserRegisteredEvent,
}
"""Реестр событий: event_type (строка в outbox) → доменный контракт."""


def _build_celery() -> Celery:
    """Создаёт Celery-приложение с broker = Valkey (redis-совместимый URL).

    Returns:
        Celery: приложение с beat-расписанием `publish_outbox_events`.
    """
    settings = get_settings()
    app = Celery(
        "ex_service",
        broker=settings.valkey_url.get_secret_value(),
        backend=settings.valkey_url.get_secret_value(),
    )
    app.conf.beat_schedule = {
        "publish-outbox-events": {
            "task": "app.infrastructure.tasks.outbox_worker.publish_outbox_events",
            "schedule": schedule(settings.outbox_worker_interval),
        }
    }
    return app


celery_app = _build_celery()


async def publish_outbox_events(
    session_factory: async_sessionmaker[AsyncSession],
    event_bus: EventBus,
    batch_limit: int = 100,
) -> int:
    """Публикует unpublish-нутые события из outbox в event bus.

    Тик: выборка записей с published_at IS NULL (ORDER BY created_at, LIMIT
    batch_limit) → маппинг event_type в доменный контракт (EVENT_REGISTRY) →
    публикация → пометка published_at. At-least-once: при падении публикации
    запись остаётся unpublish-нутой (повтор на следующем тике).

    Args:
        session_factory: фабрика AsyncSession (Postgres).
        event_bus: шина доменных событий (публикация после выбора выборки).
        batch_limit: максимум записей за тик.

    Returns:
        int: количество опубликованных событий.
    """
    published = 0
    async with session_factory() as session:
        repo = OutboxRepository(session)
        rows = await repo.fetch_unpublished(limit=batch_limit)
        if not rows:
            return 0
        for row in rows:
            event = _build_event(row.event_type, row.payload)
            if event is None:
                # Неизвестный event_type: помечаем, чтобы не залипать в цикле.
                logger.warning("outbox_unknown_event_type", event_type=row.event_type)
                await repo.mark_published([row.id])
                await session.commit()
                continue
            try:
                await event_bus.publish(event)
            except Exception:
                # Публикация упала: не помечаем — повтор на следующем тике.
                logger.error("outbox_publish_failed", event_type=row.event_type)
                continue
            await repo.mark_published([row.id])
            await session.commit()
            published += 1
    return published


def _build_event(event_type: str, payload: dict[str, Any]) -> Any | None:
    """Маппит запись outbox в доменный контракт (EVENT_REGISTRY).

    Args:
        event_type: имя события из outbox.
        payload: jsonb-поля события.

    Returns:
        Экземпляр доменного события или None (неизвестный event_type).
    """
    event_class = EVENT_REGISTRY.get(event_type)
    if event_class is None:
        return None
    # Поля payload → kwargs контракта (неизвестные поля игнорируются).
    known = {f.name for f in fields(event_class)}
    kwargs = {k: v for k, v in payload.items() if k in known}
    # created_at — обязательное поле контракта: если нет в payload,
    # подставляем время публикации (now).
    if "created_at" not in kwargs:
        kwargs["created_at"] = datetime.now(UTC)
    return event_class(**kwargs)


@celery_app.task(name="app.infrastructure.tasks.outbox_worker.publish_outbox_events")
def publish_outbox_events_task() -> int:
    """Celery-задача: тик публикации outbox (обёртка над async-функцией).

    Returns:
        int: количество опубликованных событий.
    """
    settings = get_settings()
    engine = create_async_engine(settings.ex_db_url.get_secret_value(), pool_pre_ping=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    event_bus = EventBus()
    try:
        return asyncio.run(publish_outbox_events(session_factory, event_bus))
    finally:
        asyncio.run(engine.dispose())
