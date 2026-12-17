"""ORM-модели модуля audit (public surface — read-only снаружи).

Модель SecurityEvent — append-only журнал вердиктов защиты (блокировки IP/учёток).
См. openspec/changes/add-security-events-table/specs/security_events/spec.md.
"""

import enum
import uuid
from datetime import datetime

from app.core.database import Base
from sqlalchemy import Enum, Index, LargeBinary, func
from sqlalchemy.dialects.postgresql import INET, JSONB, TIMESTAMP, UUID
from sqlalchemy.orm import Mapped, mapped_column


class SecurityEventType(enum.StrEnum):
    """Тип вердикта защиты (enum в Postgres: security_event_type)."""

    IP_BLOCKED = "ip_blocked"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_UNLOCKED = "account_unlocked"
    IP_UNBLOCKED = "ip_unblocked"
    RISK_ALERT = "risk_alert"


class SubjectType(enum.StrEnum):
    """Тип субъекта вердикта (enum в Postgres: subject_type)."""

    IP = "ip"
    ACCOUNT = "account"
    USER = "user"


class SecurityEvent(Base):
    """Вердикт защиты (append-only журнал).

    Таблица: security_events (миграция 0004).
    PK: id (UUID v7, генерируется в приложении).
    Append-only: только INSERT, UPDATE/DELETE запрещены.
    Порядок колонок: id → даты (created_at) → данные (event_type, subject_type,
    subject_hash, ip_address, details).
    """

    __tablename__ = "security_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        comment="UUID v7 (генерируется в приложении, временная сортировка)",
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="Время создания вердикта",
    )
    event_type: Mapped[SecurityEventType] = mapped_column(
        Enum(SecurityEventType, name="security_event_type", create_type=False),
        nullable=False,
        comment="Тип вердикта: ip_blocked, account_locked, account_unlocked, "
        "ip_unblocked, risk_alert",
    )
    subject_type: Mapped[SubjectType] = mapped_column(
        Enum(SubjectType, name="subject_type", create_type=False),
        nullable=False,
        comment="Тип субъекта: ip, account, user",
    )
    subject_hash: Mapped[bytes] = mapped_column(
        LargeBinary(),
        nullable=False,
        comment="HMAC-SHA256 субъекта (защита ПДн — не храним открытый IP/логин)",
    )
    ip_address: Mapped[str] = mapped_column(
        INET(),
        nullable=False,
        comment="IP-адрес субъекта (inet — нативный тип Postgres)",
    )
    details: Mapped[dict] = mapped_column(
        JSONB(),
        nullable=False,
        comment="Детали вердикта: причина, порог, срабатывание",
    )

    __table_args__ = (
        Index("ix_security_events_event_type_created_at", "event_type", "created_at"),
        Index("ix_security_events_subject_hash", "subject_hash"),
        Index("ix_security_events_ip_address", "ip_address"),
    )

    def __repr__(self) -> str:
        """Строковое представление вердикта."""
        return (
            f"<SecurityEvent(id={self.id}, "
            f"event_type={self.event_type.value}, "
            f"subject_type={self.subject_type.value})>"
        )
