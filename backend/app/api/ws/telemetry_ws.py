"""Endpoint WebSocket de telemetría y consumidor de Redis Pub/Sub.

- ``/ws/telemetry``: handshake autenticado con ``?token=`` (JWT con claim
  ``workspace_id``); cierra con 4401 si el token falta, es inválido o el claim
  no es un UUID. El loop atiende ``ping`` → ``pong`` y limpia el registro en
  ``finally`` ante cualquier desconexión (incluidas abruptas).

- ``redis_listener``: tarea compartida (arrancada en el lifespan) suscrita a
  ``CHANNEL_TELEMETRY`` y ``CHANNEL_WEBHOOKS``; reenvía cada mensaje **solo** a
  las conexiones del workspace dueño. Redis caído ⇒ reconexión con exponential
  backoff + jitter; la cancelación en el shutdown cierra recursos y re-lanza.
"""

import asyncio
import json
import logging
import random
import uuid
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from redis.exceptions import RedisError

from app.api.ws.connection_manager import CLOSE_UNAUTHORIZED, ConnectionManager, manager
from app.core.config import settings
from app.core.redis import CHANNEL_TELEMETRY, CHANNEL_WEBHOOKS
from app.core.security import decode_access_token

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ws"])

_BACKOFF_BASE_SEC = 0.5
_BACKOFF_CAP_SEC = 30.0


def workspace_from_token(token: str | None) -> uuid.UUID | None:
    """Extrae el claim ``workspace_id`` (UUID) del token; ``None`` si falla."""
    if not token:
        return None
    claims = decode_access_token(token)
    if not claims:
        return None
    raw = claims.get("workspace_id")
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except ValueError:
        return None


def backoff_delay(attempt: int) -> float:
    """Exponential backoff con jitter: [50%, 100%] de ``base * 2**attempt``, tope 30 s."""
    delay = min(_BACKOFF_CAP_SEC, _BACKOFF_BASE_SEC * (2 ** max(0, attempt)))
    return random.uniform(delay * 0.5, delay)


def _parse_client_message(raw: str) -> dict[str, Any]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


async def route_message(conn_manager: ConnectionManager, raw: Any) -> int:
    """Parsea un mensaje Pub/Sub y lo reenvía solo al workspace dueño.

    Mensajes no-JSON, no-objeto o sin ``workspace_id`` se descartan sin error.
    """
    if isinstance(raw, bytes | str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("ws listener: payload no-JSON descartado")
            return 0
    else:
        return 0

    if not isinstance(data, dict):
        return 0

    workspace_raw = data.get("workspace_id")
    if not workspace_raw:
        return 0
    try:
        workspace_id = uuid.UUID(str(workspace_raw))
    except ValueError:
        return 0

    return await conn_manager.send_to_workspace(workspace_id, data)


async def redis_listener() -> None:
    """Suscripción compartida a los canales de Pub/Sub con fan-out local."""
    channels = (CHANNEL_TELEMETRY, CHANNEL_WEBHOOKS)
    attempt = 0
    logger.info("ws redis listener started (channels=%s)", ",".join(channels))

    while True:
        client: aioredis.Redis | None = None
        pubsub: Any = None
        try:
            client = aioredis.from_url(
                settings.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
            pubsub = client.pubsub()
            await pubsub.subscribe(*channels)
            attempt = 0
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue
                await route_message(manager, message.get("data"))
        except asyncio.CancelledError:
            logger.info("ws redis listener cancelled")
            raise
        except (RedisError, OSError, TimeoutError) as exc:
            attempt += 1
            delay = backoff_delay(attempt)
            logger.warning(
                "ws redis listener error (attempt=%s, retry in %.1fs): %s",
                attempt,
                delay,
                exc,
            )
            await asyncio.sleep(delay)
        finally:
            if pubsub is not None:
                try:
                    await pubsub.aclose()
                except (RedisError, OSError, RuntimeError):
                    pass
            if client is not None:
                try:
                    await client.aclose()
                except (RedisError, OSError, RuntimeError):
                    pass


@router.websocket("/ws/telemetry")
async def telemetry_stream(websocket: WebSocket) -> None:
    """Stream de telemetría + eventos del workspace autenticado."""
    workspace_id = workspace_from_token(websocket.query_params.get("token"))
    if workspace_id is None:
        await websocket.close(code=CLOSE_UNAUTHORIZED)
        return

    await manager.connect(websocket, workspace_id)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "workspace_id": str(workspace_id),
                "channels": [CHANNEL_TELEMETRY, CHANNEL_WEBHOOKS],
            }
        )
        while True:
            raw = await websocket.receive_text()
            data = _parse_client_message(raw)
            if data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        logger.debug("ws client gone workspace=%s", workspace_id)
    finally:
        await manager.disconnect(websocket)
