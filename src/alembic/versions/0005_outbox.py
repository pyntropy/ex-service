"""Миграция 0005: таблица outbox (transactional outbox доменных событий).

Создаёт таблицу outbox (UUID v7 PK, event_type, payload jsonb, created_at,
published_at NULL). Событие пишется в ту же транзакцию, что и данные
(users + auth_sessions); фоновый outbox-воркер (Celery) забирает unpublish-нутые
события и публикует в event bus (at-least-once).

Порядок колонок: id → даты (created_at) → данные (event_type, payload,
published_at).

См. docs/API/registration/profile.md §9, openspec/changes/add-registration-profile/.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Создаёт таблицу outbox и индексы."""
    # Таблица outbox.
    # Порядок колонок: id → даты → данные.
    op.create_table(
        "outbox",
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
            comment="Время создания события",
        ),
        sa.Column(
            "published_at",
            sa.TIMESTAMP(timezone=True),
            nullable=True,
            comment="Время публикации (NULL = не опубликовано; заполняет воркер)",
        ),
        sa.Column(
            "event_type",
            sa.Text(),
            nullable=False,
            comment="Имя события (напр. UserRegisteredEvent)",
        ),
        sa.Column(
            "payload",
            postgresql.JSONB(),
            nullable=False,
            comment="Поля события (сериализованный контракт из shared/events.py)",
        ),
    )

    # Индекс для выборки unpublish-нутых событий воркером.
    op.create_index(
        "ix_outbox_published_at_created_at",
        "outbox",
        ["published_at", "created_at"],
    )


def downgrade() -> None:
    """Удаляет таблицу outbox и индексы."""
    op.drop_index("ix_outbox_published_at_created_at", table_name="outbox")
    op.drop_table("outbox")