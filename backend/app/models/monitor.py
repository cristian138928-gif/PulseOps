import enum
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.models.incident import Incident
    from app.models.ping_log import PingLog
    from app.models.workspace import Workspace


class MonitorStatus(str, enum.Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"
    PAUSED = "PAUSED"


class HttpMethod(str, enum.Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


class Monitor(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "monitors"
    __table_args__ = (
        Index("ix_monitors_workspace_id", "workspace_id"),
        CheckConstraint(
            "interval_sec >= 1",
            name="ck_monitors_interval_sec_positive",
        ),
        CheckConstraint(
            "expected_status BETWEEN 100 AND 599",
            name="ck_monitors_expected_status_range",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[HttpMethod] = mapped_column(
        Enum(
            HttpMethod,
            name="http_method",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=HttpMethod.GET,
        server_default=HttpMethod.GET.value,
    )
    interval_sec: Mapped[int] = mapped_column(
        Integer, nullable=False, default=60, server_default="60"
    )
    expected_status: Mapped[int] = mapped_column(
        Integer, nullable=False, default=200, server_default="200"
    )
    current_status: Mapped[MonitorStatus] = mapped_column(
        Enum(
            MonitorStatus,
            name="monitor_status",
            values_callable=lambda e: [s.value for s in e],
        ),
        nullable=False,
        default=MonitorStatus.PAUSED,
        server_default=MonitorStatus.PAUSED.value,
    )
    timeout_sec: Mapped[float] = mapped_column(nullable=False, default=10.0, server_default="10.0")
    degraded_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    headers: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True, default=None, server_default=None
    )
    is_active: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")

    workspace: Mapped["Workspace"] = relationship(back_populates="monitors")
    ping_logs: Mapped[list["PingLog"]] = relationship(
        back_populates="monitor",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="monitor",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
