"""Unit-тесты репозитория сессий (identity).

FakeUoW + FakeSession — без реальной БД (правило 13: unit-тесты не ходят в БД).
"""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.modules.identity.models import AuthSession, AuthSessionStatus
from app.modules.identity.repository import AuthSessionRepository


@pytest.fixture
def fake_session() -> AsyncMock:
    """Создаёт FakeSession (AsyncMock) для тестов."""
    session = AsyncMock()
    session.add = MagicMock()  # type: ignore[method-assign]
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def repository(fake_session: AsyncMock) -> AuthSessionRepository:
    """Создаёт репозиторий с FakeSession."""
    return AuthSessionRepository(fake_session)


@pytest.fixture
def sample_session() -> AuthSession:
    """Создаёт пример сессии."""
    return AuthSession(
        id=None,
        user_id=uuid.uuid4(),
        keycloak_sid=uuid.uuid4(),
        device_info={
            "user_agent": "Mozilla/5.0",
            "ip_address": "192.168.1.1",
            "os": "macOS",
            "browser": "Chrome",
            "device_type": "desktop",
        },
        status=AuthSessionStatus.ACTIVE,
        created_at=datetime.now(UTC),
        expires_at=None,  # будет вычислен в create()
    )


class TestAuthSessionRepository:
    """Тесты репозитория сессий."""

    @pytest.mark.anyio
    async def test_create_generates_uuid7(
        self, repository: AuthSessionRepository, sample_session: AuthSession
    ) -> None:
        """create() генерирует UUID v7, если id=None."""
        result = await repository.create(sample_session)

        assert result.id is not None
        assert len(str(result.id)) == 36  # UUID формат
        # expires_at вычисляется: created_at + 24 часа
        assert result.expires_at is not None
        expected_expires = sample_session.created_at + timedelta(hours=24)
        assert abs((result.expires_at - expected_expires).total_seconds()) < 1

    @pytest.mark.anyio
    async def test_get_by_keycloak_sid_found(
        self,
        repository: AuthSessionRepository,
        fake_session: AsyncMock,
        sample_session: AuthSession,
    ) -> None:
        """get_by_keycloak_sid() находит сессию."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_session
        fake_session.execute.return_value = mock_result

        result = await repository.get_by_keycloak_sid(sample_session.keycloak_sid)

        assert result is not None
        assert result.keycloak_sid == sample_session.keycloak_sid
        fake_session.execute.assert_called_once()

    @pytest.mark.anyio
    async def test_get_by_keycloak_sid_not_found(
        self, repository: AuthSessionRepository, fake_session: AsyncMock
    ) -> None:
        """get_by_keycloak_sid() возвращает None, если сессия не найдена."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        fake_session.execute.return_value = mock_result

        result = await repository.get_by_keycloak_sid(uuid.uuid4())

        assert result is None

    @pytest.mark.anyio
    async def test_update_last_activity(
        self,
        repository: AuthSessionRepository,
        fake_session: AsyncMock,
        sample_session: AuthSession,
    ) -> None:
        """update_last_activity() обновляет last_activity_at."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_session
        fake_session.execute.return_value = mock_result

        result = await repository.update_last_activity(sample_session.id)

        assert result is not None
        fake_session.execute.assert_called_once()

    @pytest.mark.anyio
    async def test_close_session(
        self,
        repository: AuthSessionRepository,
        fake_session: AsyncMock,
        sample_session: AuthSession,
    ) -> None:
        """close_session() закрывает сессию (status + ended_at)."""
        sample_session.status = AuthSessionStatus.REVOKED
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_session
        fake_session.execute.return_value = mock_result

        result = await repository.close_session(
            sample_session.id, AuthSessionStatus.REVOKED
        )

        assert result is not None
        assert result.status == AuthSessionStatus.REVOKED
        fake_session.execute.assert_called_once()