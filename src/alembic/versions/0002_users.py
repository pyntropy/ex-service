"""Миграция 0002: таблица users (профиль пользователя ex-service).

Создаёт:
- enum user_status (pending_verification, active, blocked, deleted);
- extension citext (для case-insensitive email);
- таблицу users (UUID v7 PK, keycloak_user_id UNIQUE, email UNIQUE,
  phone NOT NULL, full_name NOT NULL, status, таймстемпы).

См. docs/implementation-plan.md группа 1.1, openspec/changes/add-users-table/.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Создаёт enum user_status, extension citext и таблицу users."""
    # Extension citext для case-insensitive email.
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")

    # Enum user_status.
    user_status = postgresql.ENUM(
        "pending_verification",
        "active",
        "blocked",
        "deleted",
        name="user_status",
        create_type=False,
    )
    user_status.create(op.get_bind(), checkfirst=True)

    # Таблица users.
    # Порядок колонок: id → даты (created_at, updated_at, deleted_at) → данные (keycloak_user_id, email, phone, full_name) → статус.
    op.create_table(
        "users",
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
            comment="Время создания записи",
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
            "deleted_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
            comment="Время удаления (NULL = активен, soft delete)",
        ),
        sa.Column(
            "keycloak_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            unique=True,
            comment="UUID из Keycloak (claim sub)",
        ),
        sa.Column(
            "email",
            postgresql.CITEXT(),
            nullable=False,
            unique=True,
            comment="Email пользователя (case-insensitive)",
        ),
        sa.Column(
            "phone",
            sa.Text(),
            nullable=False,
            comment="Телефон в E.164 (+79001234567), обязателен",
        ),
        sa.Column(
            "full_name",
            sa.Text(),
            nullable=False,
            comment="ФИО пользователя",
        ),
        sa.Column(
            "status",
            user_status,
            nullable=False,
            server_default="pending_verification",
            comment="Статус пользователя",
        ),
    )

    # Индексы.
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index(
        "ix_users_keycloak_user_id", "users", ["keycloak_user_id"], unique=True
    )
    op.create_index("ix_users_status", "users", ["status"])


def downgrade() -> None:
    """Удаляет таблицу users, индексы и enum user_status."""
    op.drop_index("ix_users_status", table_name="users")
    op.drop_index("ix_users_keycloak_user_id", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")

    # Удаляем enum.
    user_status = postgresql.ENUM(name="user_status")
    user_status.drop(op.get_bind(), checkfirst=True)