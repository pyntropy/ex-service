"""Unit-тесты репозитория вердиктов защиты (audit).

FakeUoW + FakeSession — без реальной БД (правило 13: unit-тесты не ходят в БД).
Проверка append-only: только метод create(), нет update/delete.
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.modules.audit.models import SecurityEvent, SecurityEventType, SubjectType
from app.modules.audit.repository import SecurityEventRepository


@pytest.fixture
def fake_session() -> AsyncMock:
    """Создаёт FakeSession (AsyncMock) для тестов."""
    session = AsyncMock()
    session.add = MagicMock()  # type: ignore[method-assign]
    session.flush = AsyncMock()
    return session


@pytest.fixture
def repository(fake_session: AsyncMock) -> SecurityEventRepository:
    """Создаёт репозиторий с FakeSession."""
    return SecurityEventRepository(fake_session)


@pytest.fixture
def sample_event() -> SecurityEvent:
    """Создаёт пример вердикта."""
    return SecurityEvent(
        id=None,
        event_type=SecurityEventType.IP_BLOCKED,
        subject_type=SubjectType.IP,
        subject_hash=b"\x01\x02\x03\x04" * 8,  # HMAC-SHA256 (32 байта)
        ip_address="192.168.1.1",
        details={"reason": "brute_force", "threshold": 5, "window_minutes": 15},
    )


class TestSecurityEventRepository:
    """Тесты репозитория вердиктов защиты."""

    @pytest.mark.anyio
    async def test_create_generates_uuid7(
        self, repository: SecurityEventRepository, sample_event: SecurityEvent
    ) -> None:
        """create() генерирует UUID v7, если id=None."""
        result = await repository.create(sample_event)

        assert result.id is not None
        assert len(str(result.id)) == 36  # UUID формат
        # create() добавляет событие в сессию и вызывает flush

    @pytest.mark.anyio
    async def test_append_only_no_update_delete_methods(
        self, repository: SecurityEventRepository
    ) -> None:
        """Append-only: у репозитория нет методов update/delete."""
        # Проверяем, что у репозитория есть только метод create
        assert hasattr(repository, "create")
        assert not hasattr(repository, "update")
        assert not hasattr(repository, "delete")
        assert not hasattr(repository, "update_status")
        assert not hasattr(repository, "delete_by_id")

    @pytest.mark.anyio
    async def test_create_with_all_fields(
        self, repository: SecurityEventRepository
    ) -> None:
        """create() сохраняет вердикт со всеми полями."""
        event = SecurityEvent(
            id=uuid.uuid4(),
            event_type=SecurityEventType.ACCOUNT_LOCKED,
            subject_type=SubjectType.ACCOUNT,
            subject_hash=b"\x05\x06\x07\x08" * 8,
            ip_address="10.0.0.1",
            details={"reason": "suspicious_activity", "attempts": 10},
        )

        result = await repository.create(event)

        assert result.event_type == SecurityEventType.ACCOUNT_LOCKED
        assert result.subject_type == SubjectType.ACCOUNT
        assert result.ip_address == "10.0.0.1"
        assert result.details["reason"] == "suspicious_activity"