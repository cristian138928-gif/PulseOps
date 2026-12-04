import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.monitor import Monitor


class HourlyRollup(Base):
    """Promedio horario pre-agregado por monitor para gráficas rápidas de SLA/latencia."""

    __tablename__ = "hourly_rollups"
    __table_args__ = (
        UniqueConstraint("monitor_id", "bucket_start", name="uq_hourly_rollups_monitor_bucket"),
        Index("ix_hourly_rollups_monitor_id_bucket_start", "monitor_id", "bucket_start"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    monitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitors.id", ondelete="CASCADE"),
        nullable=False,
    )
    bucket_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    total_pings: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    success_pings: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    uptime_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)

    monitor: Mapped["Monitor"] = relationship()
