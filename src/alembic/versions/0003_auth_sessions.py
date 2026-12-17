"""Миграция 0003: таблица auth_sessions (журнал сессий пользователей).

Создаёт:
- enum auth_session_status (active, expired, revoked);
- таблицу auth_sessions (UUID v7 PK, FK → users.id, keycloak_sid UNIQUE,
  device_info jsonb, status, таймстемпы).

Порядок колонок: id → даты (created_at, updated_at, ended_at) → данные
(user_id, keycloak_sid, device_info) → статус → таймстемпы активности
(last_activity_at, expires_at).

См. docs/implementation-plan.md группа 1.2, openspec/changes/add-auth-sessions-table/.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Создаёт enum auth_session_status и таблицу auth_sessions."""
    # Enum auth_session_status.
    auth_session_status = postgresql.ENUM(
        "active",
        "expired",
        "revoked",
        name="auth_session_status",
        create_type=False,
    )
    auth_session_status.create(op.get_bind(), checkfirst=True)

    # Таблица auth_sessions.
    # Порядок колонок: id → даты → данные → статус → таймстемпы активности.
    op.create_table(
        "auth_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            comment="UUID v7 (генерируется в приложении, временная сортировка)",
        ),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="Время создания сессии",
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            comment="Время последнего обновления",
        ),
        sa.Column(
            "ended_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
            comment="Время завершения сессии (NULL = активна)",
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            comment="FK → users.id (владелец сессии)",
        ),
        sa.Column(
            "keycloak_sid",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            unique=True,
            comment="sid из Keycloak (claim в JWT), связь с IdP-сессией",
        ),
        sa.Column(
            "device_info",
            postgresql.JSONB(),
            nullable=False,
            comment="Информация об устройстве: user_agent, ip_address, os, browser, device_type",
        ),
        sa.Column(
            "status",
            auth_session_status,
            nullable=False,
            server_default="active",
            comment="Статус сессии",
        ),
        sa.Column(
            "last_activity_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
            comment="Время последней активности (обновляется не чаще раза в N минут)",
        ),
        sa.Column(
            "expires_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            comment="Абсолютный лимит жизни сессии (24 часа от created_at, вычисляется в приложении)",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_auth_sessions_user_id",
            ondelete="CASCADE",
        ),
    )

    # Индексы.
    op.create_index("ix_auth_sessions_user_id_status", "auth_sessions", ["user_id", "status"])
    op.create_index("ix_auth_sessions_status_expires_at", "auth_sessions", ["status", "expires_at"])
    op.create_index("ix_auth_sessions_keycloak_sid", "auth_sessions", ["keycloak_sid"], unique=True)


def downgrade() -> None:
    """Удаляет таблицу auth_sessions, индексы и enum auth_session_status."""
    op.drop_index("ix_auth_sessions_keycloak_sid", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_status_expires_at", table_name="auth_sessions")
    op.drop_index("ix_auth_sessions_user_id_status", table_name="auth_sessions")
    op.drop_table("auth_sessions")

    # Удаляем enum.
    auth_session_status = postgresql.ENUM(name="auth_session_status")
    auth_session_status.drop(op.get_bind(), checkfirst=True)