"""Endpoints REST de monitores: creación y métricas."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.monitor import MetricsOut, MonitorCreate, MonitorOut
from app.services import monitor_service

router = APIRouter(prefix="/monitors", tags=["monitors"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.post(
    "",
    response_model=MonitorOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_monitor(
    payload: MonitorCreate,
    db: DbSession,
) -> MonitorOut:
    """Crea un nuevo monitor HTTP (URL, método, headers, timeout, umbral degradado)."""
    monitor = await monitor_service.create_monitor(db, payload)
    return MonitorOut.model_validate(monitor)


@router.get("/{monitor_id}/metrics", response_model=MetricsOut)
async def get_monitor_metrics(
    monitor_id: uuid.UUID,
    db: DbSession,
) -> MetricsOut:
    """Disponibilidad (24h/7d/30d), latencia promedio, P95 y serie temporal."""
    data = await monitor_service.get_metrics(db, monitor_id)
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Monitor not found",
        )
    return MetricsOut(**data)
