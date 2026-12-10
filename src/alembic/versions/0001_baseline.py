"""Baseline-миграция ex-service: пустая схема приложения.

Создаёт только таблицу alembic_version средствами Alembic (D-08).
Таблицы бизнес-модулей (identity, kyc, documents…) появятся в subsequent
миграциях — этот файл intentionally no-op.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Пустая схема: nothing to do.

    Таблицу alembic_version создаёт сам Alembic при применении ревизии.
    """
    pass


def downgrade() -> None:
    """Откат baseline: ничего не удаляем.

    Alembic сам удалит alembic_version при downgrade base.
    """
    pass