"""Apertura y cierre automáticos de incidentes SRE."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.incident import Incident, IncidentStatus
from app.models.monitor import Monitor


async def get_open_incident(session: AsyncSession, monitor_id: uuid.UUID) -> Incident | None:
    """Incidente no resuelto del monitor (cualquier estado distinto de RESOLVED)."""
    result = await session.execute(
        select(Incident)
        .where(
            Incident.monitor_id == monitor_id,
            Incident.status != IncidentStatus.RESOLVED,
        )
        .order_by(Incident.started_at.desc())
        .limit(1)
    )
    return result.scalars().first()


async def open_incident(session: AsyncSession, monitor: Monitor, cause: str) -> Incident:
    """Abre un incidente INVESTIGATING si no hay uno ya abierto (idempotente)."""
    existing = await get_open_incident(session, monitor.id)
    if existing is not None:
        return existing

    incident = Incident(
        monitor_id=monitor.id,
        status=IncidentStatus.INVESTIGATING,
        cause=cause,
    )
    session.add(incident)
    await session.flush()
    await session.refresh(incident)
    return incident


async def resolve_open_incident(session: AsyncSession, monitor_id: uuid.UUID) -> Incident | None:
    """Marca el incidente abierto como RESOLVED; no-op si no hay ninguno."""
    incident = await get_open_incident(session, monitor_id)
    if incident is None:
        return None

    incident.status = IncidentStatus.RESOLVED
    incident.resolved_at = datetime.now(UTC)
    await session.flush()
    return incident
