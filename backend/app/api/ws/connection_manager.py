"""Gestión de conexiones WebSocket locales, aisladas por workspace.

El multi-instancia lo resuelve Redis Pub/Sub: cada proceso mantiene su propio
:class:`ConnectionManager` y hace el fan-out local de los mensajes que llegan
por los canales compartidos. Un solo event loop (asyncio) ⇒ sin bloqueos.
"""

import logging
import uuid

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect

logger = logging.getLogger(__name__)

# Código de cierre WebSocket "application error" para auth fallida.
CLOSE_UNAUTHORIZED = 4401


class ConnectionManager:
    """Registro de sockets vivos por workspace (singleton por proceso)."""

    def __init__(self) -> None:
        self._rooms: dict[uuid.UUID, set[WebSocket]] = {}
        self._room_of: dict[WebSocket, uuid.UUID] = {}

    async def connect(self, websocket: WebSocket, workspace_id: uuid.UUID) -> None:
        """Acepta el handshake y registra el socket en la sala del workspace."""
        await websocket.accept()
        self._rooms.setdefault(workspace_id, set()).add(websocket)
        self._room_of[websocket] = workspace_id
        logger.debug("ws connected workspace=%s total=%s", workspace_id, self.stats())

    async def disconnect(self, websocket: WebSocket) -> None:
        """Retira el socket; elimina la sala si queda vacía. No-op si no existía."""
        workspace_id = self._room_of.pop(websocket, None)
        if workspace_id is None:
            return
        room = self._rooms.get(workspace_id)
        if room is not None:
            room.discard(websocket)
            if not room:
                self._rooms.pop(workspace_id, None)
                logger.debug("ws room emptied workspace=%s", workspace_id)

    async def send_to_workspace(self, workspace_id: uuid.UUID, message: dict) -> int:
        """Envía `message` a todas las conexiones del workspace; devuelve envíos OK.

        Un socket muerto se retira de la sala sin interrumpir el resto del fan-out.
        """
        room = self._rooms.get(workspace_id)
        if not room:
            return 0

        sent = 0
        for websocket in list(room):
            try:
                await websocket.send_json(message)
                sent += 1
            except (RuntimeError, OSError, WebSocketDisconnect) as exc:
                logger.debug("ws dead socket removed (%s): %s", workspace_id, exc)
                await self.disconnect(websocket)
        return sent

    async def broadcast_all(self, message: dict) -> int:
        """Envía `message` a todas las salas; devuelve el total de envíos OK."""
        total = 0
        for workspace_id in list(self._rooms):
            total += await self.send_to_workspace(workspace_id, message)
        return total

    def stats(self) -> dict[str, int]:
        """Conexiones activas por workspace (str(uuid) para serialización)."""
        return {str(workspace_id): len(room) for workspace_id, room in self._rooms.items()}

    async def shutdown(self) -> None:
        """Cierra todas las conexiones con 1001 (going away) y limpia el estado."""
        for websocket in list(self._room_of):
            try:
                await websocket.close(code=1001)
            except (RuntimeError, OSError, WebSocketDisconnect):
                pass
        self._rooms.clear()
        self._room_of.clear()


# Singleton por proceso (uno por worker de uvicorn).
manager = ConnectionManager()
