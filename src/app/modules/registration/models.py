"""ORM-модели модуля registration (public surface — read-only снаружи).

Модель Outbox — transactional outbox доменных событий (миграция 0005).
Событие UserRegisteredEvent пишется в ту же транзакцию, что и users;
фоновый outbox-воркер (Celery) публикует unpublish-нутые события (at-least-once).

См. openspec/changes/add-registration-profile/, docs/API/registration/profile.md §9.
"""

import uuid
from datetime import datetime

from app.core.database import Base
from sqlalchemy import Text, func
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column


class Outbox(Base):
    """Запись transactional outbox (append-only: только INSERT).

    Таблица: outbox (миграция 0005).
    PK: id (UUID v7, генерируется в приложении).
    Порядок колонок: id → даты → данные.
    """

    __tablename__ = "outbox"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        comment="UUID v7 (генерируется в приложении, временная сортировка)",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Время создания события",
    )
    published_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=True,
        comment="Время публикации (NULL = не опубликовано; заполняет воркер)",
    )
    event_type: Mapped[str] = mapped_column(
        Text(),
        nullable=False,
        comment="Имя события (напр. UserRegisteredEvent)",
    )
    payload: Mapped[dict] = mapped_column(
        JSONB(),
        nullable=False,
        comment="Поля события (сериализованный контракт из shared/events.py)",
    )

    def __repr__(self) -> str:
        """Строковое представление события."""
        published = self.published_at is not None
        return f"<Outbox(id={self.id}, event_type={self.event_type}, published={published})>"
