"""Миграция 0004: таблица security_events (append-only журнал вердиктов защиты).

Создаёт:
- enum security_event_type (ip_blocked, account_locked, account_unlocked, ip_unblocked, risk_alert);
- enum subject_type (ip, account, user);
- таблицу security_events (UUID v7 PK, event_type, subject_type, subject_hash bytea,
  ip_address inet, details jsonb, created_at).

Порядок колонок: id → даты (created_at) → данные (event_type, subject_type,
subject_hash, ip_address, details).

Append-only: только INSERT, UPDATE/DELETE запрещены (на уровне приложения —
репозиторий содержит только create()).

См. docs/implementation-plan.md группа 1.3, openspec/changes/add-security-events-table/.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Создаёт enum security_event_type, subject_type и таблицу security_events."""
    # Enum security_event_type.
    security_event_type = postgresql.ENUM(
        "ip_blocked",
        "account_locked",
        "account_unlocked",
        "ip_unblocked",
        "risk_alert",
        name="security_event_type",
        create_type=False,
    )
    security_event_type.create(op.get_bind(), checkfirst=True)

    # Enum subject_type.
    subject_type = postgresql.ENUM(
        "ip",
        "account",
        "user",
        name="subject_type",
        create_type=False,
    )
    subject_type.create(op.get_bind(), checkfirst=True)

    # Таблица security_events.
    # Порядок колонок: id → даты → данные.
    op.create_table(
        "security_events",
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
            comment="Время создания вердикта",
        ),
        sa.Column(
            "event_type",
            security_event_type,
            nullable=False,
            comment="Тип вердикта: ip_blocked, account_locked, account_unlocked, ip_unblocked, risk_alert",
        ),
        sa.Column(
            "subject_type",
            subject_type,
            nullable=False,
            comment="Тип субъекта: ip, account, user",
        ),
        sa.Column(
            "subject_hash",
            sa.LargeBinary(),
            nullable=False,
            comment="HMAC-SHA256 субъекта (защита ПДн — не храним открытый IP/логин)",
        ),
        sa.Column(
            "ip_address",
            postgresql.INET(),
            nullable=False,
            comment="IP-адрес субъекта (inet — нативный тип Postgres)",
        ),
        sa.Column(
            "details",
            postgresql.JSONB(),
            nullable=False,
            comment="Детали вердикта: причина, порог, срабатывание",
        ),
    )

    # Индексы.
    op.create_index(
        "ix_security_events_event_type_created_at",
        "security_events",
        ["event_type", "created_at"],
    )
    op.create_index("ix_security_events_subject_hash", "security_events", ["subject_hash"])
    op.create_index("ix_security_events_ip_address", "security_events", ["ip_address"])


def downgrade() -> None:
    """Удаляет таблицу security_events, индексы и enum-типы."""
    op.drop_index("ix_security_events_ip_address", table_name="security_events")
    op.drop_index("ix_security_events_subject_hash", table_name="security_events")
    op.drop_index("ix_security_events_event_type_created_at", table_name="security_events")
    op.drop_table("security_events")

    # Удаляем enum-типы.
    subject_type = postgresql.ENUM(name="subject_type")
    subject_type.drop(op.get_bind(), checkfirst=True)

    security_event_type = postgresql.ENUM(name="security_event_type")
    security_event_type.drop(op.get_bind(), checkfirst=True)