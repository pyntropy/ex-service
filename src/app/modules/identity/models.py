"""ORM-модели модуля identity (public surface — read-only снаружи).

Модель User — профиль пользователя ex-service (ФИО, email, телефон, статус).
См. openspec/changes/add-users-table/specs/users/spec.md.
"""

import enum
import uuid
from datetime import datetime

from app.core.database import Base
from sqlalchemy import Enum, ForeignKey, Index, Text, func
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship


class UserStatus(enum.StrEnum):
    """Статус пользователя (enum в Postgres: user_status)."""

    PENDING_VERIFICATION = "pending_verification"
    ACTIVE = "active"
    BLOCKED = "blocked"
    DELETED = "deleted"


class User(Base):
    """Профиль пользователя ex-service.

    Таблица: users (миграция 0002; ФИО в трёх колонках — миграция 0006).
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
    last_name: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
        comment="Фамилия пользователя",
    )
    first_name: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
        comment="Имя пользователя",
    )
    middle_name: Mapped[str | None] = mapped_column(
        Text(),
        nullable=True,
        comment="Отчество пользователя (NULL — не указано)",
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


class AuthSessionStatus(enum.StrEnum):
    """Статус сессии (enum в Postgres: auth_session_status)."""

    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"


class AuthSession(Base):
    """Сессия пользователя ex-service (журнал активных сессий).

    Таблица: auth_sessions (миграция 0003).
    PK: id (UUID v7, генерируется в приложении).
    FK: user_id → users.id (владелец сессии).
    Порядок колонок: id → даты → данные → статус → таймстемпы активности.
    """

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        comment="UUID v7 (генерируется в приложении, временная сортировка)",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Время создания сессии",
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Время последнего обновления",
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=True,
        comment="Время завершения сессии (NULL = активна)",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        comment="FK → users.id (владелец сессии)",
    )
    keycloak_sid: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        unique=True,
        comment="sid из Keycloak (claim в JWT), связь с IdP-сессией",
    )
    device_info: Mapped[dict] = mapped_column(
        JSONB(),
        nullable=False,
        comment="Информация об устройстве: user_agent, ip_address, os, browser, device_type",
    )
    status: Mapped[AuthSessionStatus] = mapped_column(
        Enum(AuthSessionStatus, name="auth_session_status", create_type=False),
        nullable=False,
        default=AuthSessionStatus.ACTIVE,
        comment="Статус сессии",
    )
    last_activity_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Время последней активности (обновляется не чаще раза в N минут)",
    )
    expires_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        comment="Абсолютный лимит жизни сессии (24 часа от created_at, вычисляется в приложении)",
    )

    # Связь с пользователем.
    user: Mapped["User"] = relationship("User", backref="sessions")

    __table_args__ = (
        Index("ix_auth_sessions_user_id_status", "user_id", "status"),
        Index("ix_auth_sessions_status_expires_at", "status", "expires_at"),
        Index("ix_auth_sessions_keycloak_sid", "keycloak_sid", unique=True),
    )

    def __repr__(self) -> str:
        """Строковое представление сессии."""
        return f"<AuthSession(id={self.id}, user_id={self.user_id}, status={self.status.value})>"
