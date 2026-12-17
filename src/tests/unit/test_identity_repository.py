"""Unit-тесты репозитория пользователей (identity).

FakeUoW + FakeSession — без реальной БД (правило 13: unit-тесты не ходят в БД).
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.modules.identity.models import User, UserStatus
from app.modules.identity.repository import UserRepository


@pytest.fixture
def fake_session() -> AsyncMock:
    """Создаёт FakeSession (AsyncMock) для тестов."""
    session = AsyncMock()
    session.add = MagicMock()  # type: ignore[method-assign]
    session.flush = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def repository(fake_session: AsyncMock) -> UserRepository:
    """Создаёт репозиторий с FakeSession."""
    return UserRepository(fake_session)


@pytest.fixture
def sample_user() -> User:
    """Создаёт пример пользователя."""
    return User(
        id=None,
        keycloak_user_id=uuid.uuid4(),
        email="user@example.com",
        phone="+79001234567",
        last_name="Тестов",
        first_name="Тест",
        middle_name="Тестович",
        status=UserStatus.PENDING_VERIFICATION,
    )


class TestUserRepository:
    """Тесты репозитория пользователей."""

    @pytest.mark.anyio
    async def test_create_generates_uuid7(
        self, repository: UserRepository, sample_user: User
    ) -> None:
        """create() генерирует UUID v7, если id=None."""
        result = await repository.create(sample_user)

        assert result.id is not None
        assert len(str(result.id)) == 36  # UUID формат
        # create() добавляет пользователя в сессию и вызывает flush

    @pytest.mark.anyio
    async def test_get_by_email_found(
        self, repository: UserRepository, fake_session: AsyncMock, sample_user: User
    ) -> None:
        """get_by_email() находит пользователя."""
        # Mock: execute возвращает результат с scalar_one_or_none
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        fake_session.execute.return_value = mock_result

        result = await repository.get_by_email("user@example.com")

        assert result is not None
        assert result.email == "user@example.com"
        fake_session.execute.assert_called_once()

    @pytest.mark.anyio
    async def test_get_by_email_not_found(
        self, repository: UserRepository, fake_session: AsyncMock
    ) -> None:
        """get_by_email() возвращает None, если пользователь не найден."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        fake_session.execute.return_value = mock_result

        result = await repository.get_by_email("notfound@example.com")

        assert result is None

    @pytest.mark.anyio
    async def test_get_by_keycloak_user_id_found(
        self, repository: UserRepository, fake_session: AsyncMock, sample_user: User
    ) -> None:
        """get_by_keycloak_user_id() находит пользователя."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        fake_session.execute.return_value = mock_result

        result = await repository.get_by_keycloak_user_id(sample_user.keycloak_user_id)

        assert result is not None
        assert result.keycloak_user_id == sample_user.keycloak_user_id

    @pytest.mark.anyio
    async def test_update_status(
        self, repository: UserRepository, fake_session: AsyncMock, sample_user: User
    ) -> None:
        """update_status() обновляет статус."""
        sample_user.status = UserStatus.ACTIVE
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_user
        fake_session.execute.return_value = mock_result

        result = await repository.update_status(sample_user.id, UserStatus.ACTIVE)

        assert result is not None
        assert result.status == UserStatus.ACTIVE
        fake_session.execute.assert_called_once()
