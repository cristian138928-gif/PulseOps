"""Recepción, persistencia y difusión de eventos Webhook."""

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import CHANNEL_WEBHOOKS, publish
from app.models.webhook_event import WebhookBin, WebhookEvent

logger = logging.getLogger(__name__)


async def get_active_bin(session: AsyncSession, bin_id: uuid.UUID) -> WebhookBin | None:
    result = await session.execute(
        select(WebhookBin).where(
            WebhookBin.id == bin_id,
            WebhookBin.is_active.is_(True),
        )
    )
    return result.scalar_one_or_none()


async def ingest_event(
    session: AsyncSession,
    bin_id: uuid.UUID,
    workspace_id: uuid.UUID,
    http_method: str,
    headers: dict[str, Any],
    payload: Any,
    source_ip: str | None,
) -> WebhookEvent:
    """Persiste el evento y lo publica en Redis Pub/Sub (fire-and-forget)."""
    event = WebhookEvent(
        bin_id=bin_id,
        http_method=http_method.upper(),
        headers=headers,
        payload=payload,
        source_ip=source_ip,
    )
    session.add(event)
    await session.flush()
    await session.refresh(event)

    # Notificación inmediata vía Pub/Sub (multi-instancia)
    try:
        await publish(
            CHANNEL_WEBHOOKS,
            {
                "type": "webhook.event",
                "event_id": str(event.id),
                "bin_id": str(bin_id),
                "workspace_id": str(workspace_id),
                "http_method": event.http_method,
                "source_ip": source_ip,
                "received_at": event.received_at.isoformat() if event.received_at else None,
            },
        )
    except (ConnectionError, OSError, RuntimeError) as exc:
        # Redis caído no debe romper la ingesta del hook
        logger.warning("webhook pub/sub failed (event %s): %s", event.id, exc)

    return event
