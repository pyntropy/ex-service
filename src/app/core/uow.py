"""Unit of Work (UoW): транзакции + события (transactional outbox).

См. instructions/architecture.md — core/uow.py: ACID + события.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from app.core.event_bus import EventBus
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class UnitOfWork:
    """Unit of Work: управляет транзакцией и событиями.

    Использование:
        async with uow:
            repo.create(user)
            await uow.commit()
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        event_bus: EventBus | None = None,
    ) -> None:
        """Сохраняет фабрику сессий и шину событий.

        Args:
            session_factory: фабрика AsyncSession.
            event_bus: шина событий (опционально).
        """
        self._session_factory = session_factory
        self._event_bus = event_bus
        self._session: AsyncSession | None = None
        self._events: list[object] = []

    @property
    def session(self) -> AsyncSession:
        """Возвращает текущую сессию.

        Raises:
            RuntimeError: если UoW не активен.
        """
        if self._session is None:
            raise RuntimeError("UnitOfWork not active: используйте 'async with uow:'")
        return self._session

    def add_event(self, event: object) -> None:
        """Добавляет событие в outbox (публикуется после commit).

        Args:
            event: доменное событие.
        """
        self._events.append(event)

    async def commit(self) -> None:
        """Фиксирует транзакцию и публикует события."""
        if self._session is None:
            raise RuntimeError("UnitOfWork not active")
        await self._session.commit()
        if self._event_bus and self._events:
            for event in self._events:
                await self._event_bus.publish(event)
            self._events.clear()

    async def rollback(self) -> None:
        """Откатывает транзакцию и очищает события."""
        if self._session is None:
            raise RuntimeError("UnitOfWork not active")
        await self._session.rollback()
        self._events.clear()

    async def __aenter__(self) -> "UnitOfWork":
        """Открывает сессию."""
        self._session = self._session_factory()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Закрывает сессию (rollback при исключении)."""
        if exc_type is not None:
            await self.rollback()
        if self._session is not None:
            await self._session.close()
        self._session = None


@asynccontextmanager
async def uow_context(
    session_factory: async_sessionmaker[AsyncSession],
    event_bus: EventBus | None = None,
) -> AsyncGenerator[UnitOfWork, None]:
    """Контекстный менеджер для UoW.

    Args:
        session_factory: фабрика AsyncSession.
        event_bus: шина событий.

    Yields:
        UnitOfWork: активный UoW.
    """
    async with UnitOfWork(session_factory, event_bus) as uow:
        yield uow
