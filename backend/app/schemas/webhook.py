import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class WebhookEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bin_id: uuid.UUID
    http_method: str
    headers: dict[str, Any]
    payload: Any
    source_ip: str | None = None
    received_at: datetime


class HookAccepted(BaseModel):
    """Respuesta mínima del receptor público de webhooks."""

    event_id: uuid.UUID
    received: bool = True
