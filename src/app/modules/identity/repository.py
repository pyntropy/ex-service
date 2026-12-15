"""Репозиторий пользователей (private — импорт извне модуля запрещён).

Все запросы — через UoW (правило 4: любая операция записи внутри async with uow).
См. openspec/changes/add-users-table/specs/users/spec.md.
"""

import uuid

from app.modules.identity.models import User, UserStatus
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from uuid6 import uuid7


class UserRepository:
    """Репозиторий для работы с таблицей users.

    Все методы принимают AsyncSession (из UoW) и возвращают Result или None.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Сохраняет сессию.

        Args:
            session: AsyncSession из UoW.
        """
        self._session = session

    async def create(self, user: User) -> User:
        """Создаёт пользователя.

        Args:
            user: модель User (id генерируется здесь через uuid6).

        Returns:
            User: сохранённый пользователь.
        """
        if user.id is None:
            user.id = uuid7()
        self._session.add(user)
        await self._session.flush()
        return user

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        """Находит пользователя по ID.

        Args:
            user_id: UUID пользователя.

        Returns:
            User | None: пользователь или None.
        """
        result = await self._session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        """Находит пользователя по email (case-insensitive).

        Args:
            email: email пользователя.

        Returns:
            User | None: пользователь или None.
        """
        result = await self._session.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def get_by_keycloak_user_id(self, keycloak_user_id: uuid.UUID) -> User | None:
        """Находит пользователя по keycloak_user_id.

        Args:
            keycloak_user_id: UUID из Keycloak (claim sub).

        Returns:
            User | None: пользователь или None.
        """
        result = await self._session.execute(
            select(User).where(User.keycloak_user_id == keycloak_user_id)
        )
        return result.scalar_one_or_none()

    async def update_status(self, user_id: uuid.UUID, status: UserStatus) -> User | None:
        """Обновляет статус пользователя.

        Args:
            user_id: UUID пользователя.
            status: новый статус.

        Returns:
            User | None: обновлённый пользователь или None (если не найден).
        """
        result = await self._session.execute(
            update(User)
            .where(User.id == user_id)
            .values(status=status, updated_at=func.now())
            .returning(User)
        )
        return result.scalar_one_or_none()
