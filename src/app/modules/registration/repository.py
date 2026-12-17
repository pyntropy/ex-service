"""Repository модуля registration: доступ к таблице outbox (приватно).

Только запросы (правило архитектуры: запросы — в repository-слое):
выборка unpublish-нутых событий и пометка опубликованных (for outbox-worker).
"""

import uuid
from collections.abc import Sequence
from typing import cast

from app.modules.registration.models import Outbox
from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession


class OutboxRepository:
    """Репозиторий transactional outbox (только запросы)."""

    def __init__(self, session: AsyncSession) -> None:
        """Сохраняет сессию.

        Args:
            session: активная AsyncSession.
        """
        self._session = session

    async def fetch_unpublished(self, limit: int) -> Sequence[Outbox]:
        """Выбирает unpublish-нутые записи outbox (published_at IS NULL).

        Args:
            limit: максимум записей за тик (batch).

        Returns:
            Записи в порядке created_at (использует частичный индекс
            `(published_at) WHERE published_at IS NULL` из миграции 0005).
        """
        stmt = (
            select(Outbox)
            .where(Outbox.published_at.is_(None))
            .order_by(Outbox.created_at)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def mark_published(self, ids: Sequence[uuid.UUID]) -> int:
        """Помечает записи опубликованными (published_at = NOW()).

        Args:
            ids: идентификаторы записей outbox.

        Returns:
            Количество обновлённых записей.
        """
        if not ids:
            return 0
        stmt = update(Outbox).where(Outbox.id.in_(ids)).values(published_at=func.now())
        result = await self._session.execute(stmt)
        cursor_result = cast(CursorResult, result)
        return cursor_result.rowcount or 0
