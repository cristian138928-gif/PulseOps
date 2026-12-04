import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.monitor import Monitor


class PingLog(Base):
    """Registro de un health-check individual.

    Diseñado para particionamiento temporal por `checked_at` (PARTITION BY RANGE).
    La PK compuesta incluye `checked_at` porque es obligatoria en tablas
    particionadas de PostgreSQL.
    """

    __tablename__ = "ping_logs"
    __table_args__ = (
        Index(
            "ix_ping_logs_monitor_id_checked_at",
            "monitor_id",
            "checked_at",
            postgresql_ops={"checked_at": "DESC"},
        ),
        Index("ix_ping_logs_checked_at", "checked_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    monitor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("monitors.id", ondelete="CASCADE"),
        nullable=False,
    )
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_success: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    monitor: Mapped["Monitor"] = relationship(back_populates="ping_logs")
