"""Репозиторий вердиктов защиты (private — импорт извне модуля запрещён).

Append-only: только INSERT, методы UPDATE/DELETE отсутствуют (архитектура §12).
Все запросы — через UoW (правило 4).
См. openspec/changes/add-security-events-table/specs/security_events/spec.md.
"""


from app.modules.audit.models import SecurityEvent
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7


class SecurityEventRepository:
    """Репозиторий для работы с таблицей security_events (append-only).

    Все методы принимают AsyncSession (из UoW).
    Методы UPDATE/DELETE отсутствуют — таблица только для INSERT.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Сохраняет сессию.

        Args:
            session: AsyncSession из UoW.
        """
        self._session = session

    async def create(self, event: SecurityEvent) -> SecurityEvent:
        """Создаёт вердикт защиты (append-only INSERT).

        Args:
            event: модель SecurityEvent (id генерируется здесь через uuid6).

        Returns:
            SecurityEvent: сохранённый вердикт.
        """
        if event.id is None:
            event.id = uuid7()
        self._session.add(event)
        await self._session.flush()
        return event