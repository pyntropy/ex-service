"""Репозиторий пользователей и сессий (private — импорт извне модуля запрещён).

Все запросы — через UoW (правило 4: любая операция записи внутри async with uow).
См. openspec/changes/add-users-table/specs/users/spec.md,
openspec/changes/add-auth-sessions-table/specs/auth_sessions/spec.md.
"""

import uuid
from datetime import timedelta

from app.modules.identity.models import AuthSession, AuthSessionStatus, User, UserStatus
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


class AuthSessionRepository:
    """Репозиторий для работы с таблицей auth_sessions.

    Все методы принимают AsyncSession (из UoW) и возвращают Result или None.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Сохраняет сессию.

        Args:
            session: AsyncSession из UoW.
        """
        self._session = session

    async def create(self, auth_session: AuthSession) -> AuthSession:
        """Создаёт сессию.

        Args:
            auth_session: модель AuthSession (id генерируется здесь через uuid6).

        Returns:
            AuthSession: сохранённая сессия.
        """
        if auth_session.id is None:
            auth_session.id = uuid7()
        # Вычисляем expires_at: created_at + 24 часа.
        if auth_session.expires_at is None:
            auth_session.expires_at = auth_session.created_at + timedelta(hours=24)
        self._session.add(auth_session)
        await self._session.flush()
        return auth_session

    async def get_by_id(self, session_id: uuid.UUID) -> AuthSession | None:
        """Находит сессию по ID.

        Args:
            session_id: UUID сессии.

        Returns:
            AuthSession | None: сессия или None.
        """
        result = await self._session.execute(
            select(AuthSession).where(AuthSession.id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_by_keycloak_sid(self, keycloak_sid: uuid.UUID) -> AuthSession | None:
        """Находит сессию по keycloak_sid.

        Args:
            keycloak_sid: UUID из Keycloak (claim sid).

        Returns:
            AuthSession | None: сессия или None.
        """
        result = await self._session.execute(
            select(AuthSession).where(AuthSession.keycloak_sid == keycloak_sid)
        )
        return result.scalar_one_or_none()

    async def get_active_by_user_id(self, user_id: uuid.UUID) -> list[AuthSession]:
        """Возвращает активные сессии пользователя.

        Args:
            user_id: UUID пользователя.

        Returns:
            list[AuthSession]: список активных сессий.
        """
        result = await self._session.execute(
            select(AuthSession).where(
                AuthSession.user_id == user_id,
                AuthSession.status == AuthSessionStatus.ACTIVE,
            )
        )
        return list(result.scalars().all())

    async def update_last_activity(self, session_id: uuid.UUID) -> AuthSession | None:
        """Обновляет last_activity_at.

        Args:
            session_id: UUID сессии.

        Returns:
            AuthSession | None: обновлённая сессия или None (если не найдена).
        """
        result = await self._session.execute(
            update(AuthSession)
            .where(AuthSession.id == session_id)
            .values(last_activity_at=func.now(), updated_at=func.now())
            .returning(AuthSession)
        )
        return result.scalar_one_or_none()

    async def close_session(
        self, session_id: uuid.UUID, status: AuthSessionStatus
    ) -> AuthSession | None:
        """Закрывает сессию (status + ended_at).

        Args:
            session_id: UUID сессии.
            status: новый статус (expired или revoked).

        Returns:
            AuthSession | None: закрытая сессия или None (если не найдена).
        """
        result = await self._session.execute(
            update(AuthSession)
            .where(AuthSession.id == session_id)
            .values(status=status, ended_at=func.now(), updated_at=func.now())
            .returning(AuthSession)
        )
        return result.scalar_one_or_none()
