"""Receptor público de Webhooks — SIN autenticación JWT.

Captura cualquier método HTTP en /api/v1/hooks/{bin_uuid},
almacena cabeceras/body y notifica vía Redis Pub/Sub (base del WebSocket).
"""

import json
import logging
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.webhook import HookAccepted
from app.services import webhook_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/hooks", tags=["hooks"])

DbSession = Annotated[AsyncSession, Depends(get_db)]

# Métodos soportados por el receptor genérico
_ALLOWED = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}


async def _parse_body(request: Request) -> Any:
    """Parsea body JSON si el content-type lo indica; si no, devuelve texto raw."""
    content_type = request.headers.get("content-type", "")
    raw = await request.body()
    if not raw:
        return None
    if "application/json" in content_type:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw.decode("utf-8", errors="replace")
    return raw.decode("utf-8", errors="replace")


@router.api_route(
    "/{bin_uuid}",
    methods=list(_ALLOWED),
    response_model=HookAccepted,
)
async def receive_hook(
    bin_uuid: uuid.UUID,
    request: Request,
    db: DbSession,
) -> Response:
    """Endpoint receptor público: captura cualquier método HTTP sin JWT."""
    bin_row = await webhook_service.get_active_bin(db, bin_uuid)
    if bin_row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Webhook bin not found or inactive",
        )

    payload = await _parse_body(request)
    headers = {k: v for k, v in request.headers.items()}
    source_ip = request.client.host if request.client else None

    event = await webhook_service.ingest_event(
        session=db,
        bin_id=bin_uuid,
        workspace_id=bin_row.workspace_id,
        http_method=request.method,
        headers=headers,
        payload=payload,
        source_ip=source_ip,
    )

    body = HookAccepted(event_id=event.id, received=True)
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content=body.model_dump(mode="json"),
    )
