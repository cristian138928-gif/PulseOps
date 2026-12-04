import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.models.workspace import Workspace


class WebhookBin(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "webhook_bins"
    __table_args__ = (Index("ix_webhook_bins_workspace_id", "workspace_id"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    secret_token: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="webhook_bins")
    events: Mapped[list["WebhookEvent"]] = relationship(
        back_populates="bin",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class WebhookEvent(UUIDPkMixin, Base):
    __tablename__ = "webhook_events"
    __table_args__ = (
        Index(
            "ix_webhook_events_bin_id_received_at",
            "bin_id",
            "received_at",
            postgresql_ops={"received_at": "DESC"},
        ),
    )

    bin_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("webhook_bins.id", ondelete="CASCADE"),
        nullable=False,
    )
    http_method: Mapped[str] = mapped_column(String(10), nullable=False)
    headers: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    payload: Mapped[Any] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    source_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    bin: Mapped["WebhookBin"] = relationship(back_populates="events")
