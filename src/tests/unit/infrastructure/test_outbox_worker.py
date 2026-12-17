"""Unit-тесты outbox-воркера: публикация событий из outbox в event bus.

FakeSession + FakeEventBus — без реальной БД и Celery (правило 13).
Проверяет: публикация+пометка, unknown event_type → пометка без публикации,
падение публикации → без пометки (at-least-once).
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.core.event_bus import EventBus
from app.infrastructure.tasks.outbox_worker import publish_outbox_events
from app.modules.registration.models import Outbox
from app.shared.events import UserRegisteredEvent


class FakeOutboxRepository:
    """Fake-репозиторий outbox: заданные записи + счётчики вызовов."""

    def __init__(self, rows: Sequence[Outbox]) -> None:
        self._rows = rows
        self.marked: list[uuid.UUID] = []

    async def fetch_unpublished(self, limit: int) -> Sequence[Outbox]:
        return self._rows

    async def mark_published(self, ids: Sequence[uuid.UUID]) -> int:
        self.marked.extend(ids)
        return len(ids)


class FakeEventBus(EventBus):
    """Fake-шина событий: записывает опубликованные события."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[object] = []

    async def publish(self, event: object) -> None:
        self.published.append(event)


def _make_outbox_row(event_type: str, payload: dict) -> Outbox:
    """Создаёт запись Outbox для тестов."""
    return Outbox(
        id=uuid.uuid4(),
        created_at=datetime.now(UTC),
        published_at=None,
        event_type=event_type,
        payload=payload,
    )


@pytest.fixture
def session_factory() -> AsyncMock:
    """Fake-фабрика сессий: context manager с AsyncSession."""
    session = AsyncMock()
    session.commit = AsyncMock()

    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    return factory


@pytest.fixture
def event_bus() -> FakeEventBus:
    """Fake-шина событий."""
    return FakeEventBus()


class TestPublishOutboxEvents:
    """Тесты публикации outbox."""

    @pytest.mark.anyio
    async def test_publishes_and_marks(
        self, session_factory: AsyncMock, event_bus: FakeEventBus, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Успех: событие опубликовано, запись помечена."""
        row = _make_outbox_row(
            "UserRegisteredEvent",
            {
                "user_id": "user-1",
                "email": "user@company.ru",
                "device_info": {"ip": "1.2.3.4"},
            },
        )
        repo = FakeOutboxRepository([row])
        monkeypatch.setattr(
            "app.infrastructure.tasks.outbox_worker.OutboxRepository",
            lambda session: repo,
        )

        count = await publish_outbox_events(session_factory, event_bus)

        assert count == 1
        assert len(event_bus.published) == 1
        assert isinstance(event_bus.published[0], UserRegisteredEvent)
        assert repo.marked == [row.id]
        session_factory.return_value.__aenter__.return_value.commit.assert_awaited()

    @pytest.mark.anyio
    async def test_unknown_event_type_marked_without_publish(
        self, session_factory: AsyncMock, event_bus: FakeEventBus, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Неизвестный event_type: помечен, не опубликован (не залипает)."""
        row = _make_outbox_row("UnknownEvent", {"foo": "bar"})
        repo = FakeOutboxRepository([row])
        monkeypatch.setattr(
            "app.infrastructure.tasks.outbox_worker.OutboxRepository",
            lambda session: repo,
        )

        count = await publish_outbox_events(session_factory, event_bus)

        assert count == 0
        assert len(event_bus.published) == 0
        assert repo.marked == [row.id]

    @pytest.mark.anyio
    async def test_publish_failure_keeps_unpublished(
        self, session_factory: AsyncMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Падение публикации: запись остаётся unpublish-нутой (at-least-once)."""
        row = _make_outbox_row(
            "UserRegisteredEvent",
            {
                "user_id": "user-1",
                "email": "user@company.ru",
                "device_info": {},
            },
        )
        repo = FakeOutboxRepository([row])
        monkeypatch.setattr(
            "app.infrastructure.tasks.outbox_worker.OutboxRepository",
            lambda session: repo,
        )

        class FailingBus(EventBus):
            async def publish(self, event: object) -> None:
                raise RuntimeError("bus down")

        count = await publish_outbox_events(session_factory, FailingBus())

        assert count == 0
        assert repo.marked == []

    @pytest.mark.anyio
    async def test_empty_outbox_no_calls(
        self, session_factory: AsyncMock, event_bus: FakeEventBus, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Пустой outbox: нет публикаций и пометок."""
        repo = FakeOutboxRepository([])
        monkeypatch.setattr(
            "app.infrastructure.tasks.outbox_worker.OutboxRepository",
            lambda session: repo,
        )

        count = await publish_outbox_events(session_factory, event_bus)

        assert count == 0
        assert len(event_bus.published) == 0
        assert repo.marked == []
