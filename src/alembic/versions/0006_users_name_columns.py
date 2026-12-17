"""Миграция 0006: ФИО в трёх колонках — last_name/first_name/middle_name.

Заменяет единую колонку full_name на три колонки ФИО:
last_name (NOT NULL), first_name (NOT NULL), middle_name (NULL — отчество).
Данные из full_name («Фамилия Имя») переносятся: первое слово → last_name,
второе → first_name; отчество в старых записях отсутствует → NULL.
Колонка full_name удаляется.

Порядок колонок: id → даты → данные (keycloak_user_id, email, phone,
last_name, first_name, middle_name) → статус.

См. openspec/changes/fix-users-full-name-columns/, docs/API/registration/profile.md.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Добавляет три колонки ФИО, переносит данные из full_name, удаляет full_name."""
    # 1. Новые колонки ФИО (NOT NULL для last/first — как было для full_name).
    op.add_column(
        "users",
        sa.Column(
            "last_name",
            sa.Text(),
            nullable=False,
            server_default="",
            comment="Фамилия пользователя",
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "first_name",
            sa.Text(),
            nullable=False,
            server_default="",
            comment="Имя пользователя",
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "middle_name",
            sa.Text(),
            nullable=True,
            comment="Отчество пользователя (NULL — не указано)",
        ),
    )

    # 2. Перенос данных: «Фамилия Имя» → last_name + first_name.
    # split_part: первое слово → last_name, второе → first_name.
    # Отчество в старых записях не сохранялось — остаётся NULL.
    op.execute(
        """
        UPDATE users
        SET
            last_name = split_part(full_name, ' ', 1),
            first_name = split_part(full_name, ' ', 2)
        WHERE full_name IS NOT NULL AND full_name != ''
        """
    )

    # 3. Убираем server_default (колонки теперь заполняются приложением).
    op.alter_column("users", "last_name", server_default=None)
    op.alter_column("users", "first_name", server_default=None)

    # 4. Удаляем единую колонку full_name.
    op.drop_column("users", "full_name")


def downgrade() -> None:
    """Восстанавливает единую колонку full_name из трёх колонок ФИО."""
    # 1. Возвращаем full_name (NOT NULL — «Фамилия Имя»).
    op.add_column(
        "users",
        sa.Column(
            "full_name",
            sa.Text(),
            nullable=False,
            server_default="",
            comment="ФИО пользователя",
        ),
    )
    op.execute(
        """
        UPDATE users
        SET full_name = last_name || ' ' || first_name
        """
    )
    op.alter_column("users", "full_name", server_default=None)

    # 2. Удаляем три колонки ФИО.
    op.drop_column("users", "middle_name")
    op.drop_column("users", "first_name")
    op.drop_column("users", "last_name")