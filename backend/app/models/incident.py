import enum
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Computed,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import UUIDPkMixin

if TYPE_CHECKING:
    from app.models.monitor import Monitor


class IncidentStatus(str, enum.Enum):
    INVESTIGATING = "INVESTIGATING"
    IDENTIFIED = "IDENTIFIED"
    MONITORING = "MONITORING"
    RESOLVED = "RESOLVED"


class Incident(UUIDPkMixin, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_monitor_id_status", "monitor_id", "status"),
        Index("ix_incidents_started_at", "started_at"),
    )

    monitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitors.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[IncidentStatus] = mapped_column(
        Enum(
            IncidentStatus,
            name="incident_status",
            values_callable=lambda e: [s.value for s in e],
        ),
        nullable=False,
        default=IncidentStatus.INVESTIGATING,
        server_default=IncidentStatus.INVESTIGATING.value,
    )
    cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Duración en segundos; NULL si el incidente sigue abierto.
    duration_sec: Mapped[int | None] = mapped_column(
        Computed(
            "EXTRACT(EPOCH FROM (resolved_at - started_at))::BIGINT",
            persisted=True,
        ),
        nullable=True,
    )

    monitor: Mapped["Monitor"] = relationship(back_populates="incidents")
