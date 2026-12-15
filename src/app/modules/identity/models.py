"""ORM-модели модуля identity (public surface — read-only снаружи).

Модель User — профиль пользователя ex-service (ФИО, email, телефон, статус).
См. openspec/changes/add-users-table/specs/users/spec.md.
"""

import enum
import uuid
from datetime import datetime

from app.core.database import Base
from sqlalchemy import Enum, Index, Text, func
from sqlalchemy.dialects.postgresql import CITEXT, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column


class UserStatus(enum.StrEnum):
    """Статус пользователя (enum в Postgres: user_status)."""

    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    BLOCKED = "blocked"
    DELETED = "deleted"


class User(Base):
    """Профиль пользователя ex-service.

    Таблица: users (миграция 0002).
    PK: id (UUID v7, генерируется в приложении).
    Порядок колонок: id → даты → данные → статус.
    """

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        comment="UUID v7 (генерируется в приложении, временная сортировка)",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Время создания записи",
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Время последнего обновления",
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=True,
        comment="Время удаления (NULL = активен, soft delete)",
    )
    keycloak_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        unique=True,
        comment="UUID из Keycloak (claim sub)",
    )
    email: Mapped[str] = mapped_column(
        CITEXT(),
        nullable=False,
        unique=True,
        comment="Email пользователя (case-insensitive)",
    )
    phone: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
        comment="Телефон в E.164 (+79001234567), обязателен",
    )
    full_name: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
        comment="ФИО пользователя",
    )
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, name="user_status", create_type=False),
        nullable=False,
        default=UserStatus.PENDING_VERIFICATION,
        comment="Статус пользователя",
    )

    __table_args__ = (
        Index("ix_users_email", "email", unique=True),
        Index("ix_users_keycloak_user_id", "keycloak_user_id", unique=True),
        Index("ix_users_status", "status"),
    )

    def __repr__(self) -> str:
        """Строковое представление пользователя."""
        return f"<User(id={self.id}, email={self.email}, status={self.status.value})>"
