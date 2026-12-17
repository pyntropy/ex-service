"""Unit-тесты репозитория outbox (registration).

FakeSession (AsyncMock) — без реальной БД (правило 13: unit-тесты не ходят в БД).
Проверяет поведение fetch_unpublished (вызов execute с select) и
mark_published (вызов execute с update, rowcount).
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from app.modules.registration.repository import OutboxRepository


@pytest.fixture
def fake_session() -> AsyncMock:
    """Создаёт FakeSession (AsyncMock) с заглушкой execute().

    execute() возвращает MagicMock-результат: scalars().all() → [] и rowcount=0.
    """
    session = AsyncMock()
    result_mock = MagicMock()
    result_mock.scalars.return_value.all.return_value = []
    result_mock.rowcount = 0
    session.execute = AsyncMock(return_value=result_mock)
    return session


@pytest.fixture
def repository(fake_session: AsyncMock) -> OutboxRepository:
    """Создаёт репозиторий с FakeSession."""
    return OutboxRepository(fake_session)


class TestOutboxRepository:
    """Тесты репозитория outbox."""

    @pytest.mark.anyio
    async def test_fetch_unpublished_calls_execute(
        self, repository: OutboxRepository, fake_session: AsyncMock
    ) -> None:
        """fetch_unpublished() вызывает session.execute с select-запросом."""
        result = await repository.fetch_unpublished(limit=50)

        fake_session.execute.assert_awaited_once()
        stmt = fake_session.execute.await_args.args[0]
        # SELECT ... FROM outbox WHERE published_at IS NULL ...
        sql = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        assert "SELECT" in sql
        assert "published_at" in sql
        assert len(result) == 0

    @pytest.mark.anyio
    async def test_fetch_unpublished_returns_empty_list(self, repository: OutboxRepository) -> None:
        """fetch_unpublished() возвращает пустой список (заглушка scalars)."""
        result = await repository.fetch_unpublished(limit=10)
        assert result == []

    @pytest.mark.anyio
    async def test_mark_published_returns_rowcount(self, repository: OutboxRepository) -> None:
        """mark_published() возвращает rowcount из результата execute."""
        ids = [uuid.uuid4() for _ in range(3)]

        result = await repository.mark_published(ids)

        fake_execute = repository._session.execute
        fake_execute.assert_awaited_once()
        stmt = fake_execute.await_args.args[0]
        sql = str(stmt.compile(compile_kwargs={"literal_binds": True}))
        assert "UPDATE" in sql
        assert result == 0  # rowcount=0 по умолчанию в заглушке

    @pytest.mark.anyio
    async def test_mark_published_empty_ids_skips_execute(
        self, repository: OutboxRepository
    ) -> None:
        """mark_published() с пустым списком не вызывает execute."""
        result = await repository.mark_published([])

        assert result == 0
        repository._session.execute.assert_not_awaited()
