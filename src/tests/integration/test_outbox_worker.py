"""Интеграционный тест outbox-воркера: insert → публикация → published_at.

Тестирует полный цикл transactional outbox на реальной тестовой БД
(Postgres, conftest): запись Outbox с published_at=NULL, тик воркера
(публикация в EventBus + пометка), проверка published_at != NULL.
Изоляция: cleanup таблиц до и после теста (тестовая БД — не боевая).
"""

import uuid
from datetime import UTC, datetime

import pytest
from app.core.event_bus import EventBus
from app.infrastructure.tasks.outbox_worker import publish_outbox_events
from app.modules.registration.models import Outbox
from app.shared.events import UserRegisteredEvent
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DB_URL = "postgresql+asyncpg://ex_service:ex_service_dev@localhost:15432/ex_service"


@pytest.fixture
def session_factory() -> async_sessionmaker[AsyncSession]:
    """Фабрика сессий к тестовой БД (real Postgres)."""
    engine = create_async_engine(DB_URL, pool_pre_ping=True)
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def event_bus() -> EventBus:
    """Реальная шина событий с подписчиком-записывальщиком."""
    bus = EventBus()
    published: list[object] = []

    async def _record(event: object) -> None:
        published.append(event)

    bus.subscribe(UserRegisteredEvent, _record)
    bus.published_list = published  # type: ignore[attr-defined]
    return bus


@pytest.mark.anyio
async def test_outbox_worker_publishes_and_marks(
    session_factory: async_sessionmaker[AsyncSession],
    event_bus: EventBus,
) -> None:
    """Полный цикл: запись в outbox → тик воркера → published_at != NULL."""
    row_id = uuid.uuid4()
    # Cleanup до теста (идемпотентно).
    async with session_factory() as session:
        await session.execute(delete(Outbox).where(Outbox.id == row_id))
        await session.commit()

    # 1. Запись unpublish-нутого события в outbox.
    row = Outbox(
        id=row_id,
        created_at=datetime.now(UTC),
        published_at=None,
        event_type="UserRegisteredEvent",
        payload={
            "user_id": str(uuid.uuid4()),
            "email": "outbox-test@company.ru",
            "device_info": {"ip": "1.2.3.4"},
        },
    )
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    # 2. Тик воркера.
    published_count = await publish_outbox_events(session_factory, event_bus)

    # 3. Проверки.
    assert published_count == 1
    assert len(event_bus.published_list) == 1  # type: ignore[attr-defined]
    event = event_bus.published_list[0]  # type: ignore[attr-defined]
    assert isinstance(event, UserRegisteredEvent)

    # published_at != NULL.
    async with session_factory() as session:
        result = await session.execute(select(Outbox).where(Outbox.id == row_id))
        saved = result.scalar_one()
        assert saved.published_at is not None

    # Cleanup после теста.
    async with session_factory() as session:
        await session.execute(delete(Outbox).where(Outbox.id == row_id))
        await session.commit()
