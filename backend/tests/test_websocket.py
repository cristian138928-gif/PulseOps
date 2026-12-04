"""Pruebas del WebSocket de telemetría: manager, aislamiento y handshake."""

import json
import time
import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.api.ws.connection_manager import ConnectionManager, manager
from app.api.ws.telemetry_ws import (
    backoff_delay,
    route_message,
    workspace_from_token,
)
from app.core.security import create_access_token
from app.main import app


@pytest.fixture(autouse=True)
def clean_manager():
    """Vacía el singleton del manager antes/después de cada test."""
    manager._rooms.clear()
    manager._room_of.clear()
    yield
    manager._rooms.clear()
    manager._room_of.clear()


@pytest.fixture
def client():
    client = TestClient(app)  # sin `with`: no ejecuta el lifespan (sin scheduler/Redis)
    yield client
    client.close()


class FakeWebSocket:
    """Stub de WebSocket que registra envíos y puede simular un socket muerto."""

    def __init__(self, fail_send: bool = False) -> None:
        self.accepted = False
        self.closed_code: int | None = None
        self.sent: list[dict] = []
        self._fail_send = fail_send

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, message: dict) -> None:
        if self._fail_send:
            raise RuntimeError("socket already closed")
        self.sent.append(message)

    async def close(self, code: int = 1000) -> None:
        self.closed_code = code


# --- ConnectionManager (unitarios) -----------------------------------------


async def test_connect_registers_socket_and_stats() -> None:
    conn_manager = ConnectionManager()
    workspace_id = uuid.uuid4()
    ws = FakeWebSocket()

    await conn_manager.connect(ws, workspace_id)  # type: ignore[arg-type]

    assert ws.accepted is True
    assert conn_manager.stats() == {str(workspace_id): 1}


async def test_workspace_isolation_on_send() -> None:
    conn_manager = ConnectionManager()
    ws_a, ws_b = FakeWebSocket(), FakeWebSocket()
    workspace_a, workspace_b = uuid.uuid4(), uuid.uuid4()
    await conn_manager.connect(ws_a, workspace_a)  # type: ignore[arg-type]
    await conn_manager.connect(ws_b, workspace_b)  # type: ignore[arg-type]

    sent = await conn_manager.send_to_workspace(workspace_a, {"type": "monitor.probe"})

    assert sent == 1
    assert ws_a.sent == [{"type": "monitor.probe"}]
    assert ws_b.sent == []


async def test_disconnect_removes_socket_and_empty_room() -> None:
    conn_manager = ConnectionManager()
    workspace_id = uuid.uuid4()
    ws = FakeWebSocket()
    await conn_manager.connect(ws, workspace_id)  # type: ignore[arg-type]

    await conn_manager.disconnect(ws)  # type: ignore[arg-type]

    assert conn_manager.stats() == {}
    assert await conn_manager.send_to_workspace(workspace_id, {"x": 1}) == 0


async def test_disconnect_unknown_socket_is_noop() -> None:
    conn_manager = ConnectionManager()
    await conn_manager.disconnect(FakeWebSocket())  # type: ignore[arg-type]
    assert conn_manager.stats() == {}


async def test_dead_socket_removed_during_send() -> None:
    conn_manager = ConnectionManager()
    workspace_id = uuid.uuid4()
    dead, alive = FakeWebSocket(fail_send=True), FakeWebSocket()
    await conn_manager.connect(dead, workspace_id)  # type: ignore[arg-type]
    await conn_manager.connect(alive, workspace_id)  # type: ignore[arg-type]

    sent = await conn_manager.send_to_workspace(workspace_id, {"n": 1})

    assert sent == 1  # el socket vivo sí recibió
    assert alive.sent == [{"n": 1}]
    assert conn_manager.stats() == {str(workspace_id): 1}  # el muerto fue retirado


async def test_broadcast_all_reaches_every_room() -> None:
    conn_manager = ConnectionManager()
    ws_a, ws_b = FakeWebSocket(), FakeWebSocket()
    await conn_manager.connect(ws_a, uuid.uuid4())  # type: ignore[arg-type]
    await conn_manager.connect(ws_b, uuid.uuid4())  # type: ignore[arg-type]

    total = await conn_manager.broadcast_all({"type": "global"})

    assert total == 2
    assert ws_a.sent == ws_b.sent == [{"type": "global"}]


async def test_shutdown_closes_all_with_going_away() -> None:
    conn_manager = ConnectionManager()
    ws = FakeWebSocket()
    await conn_manager.connect(ws, uuid.uuid4())  # type: ignore[arg-type]

    await conn_manager.shutdown()

    assert ws.closed_code == 1001
    assert conn_manager.stats() == {}


# --- workspace_from_token ---------------------------------------------------


def test_workspace_from_token_valid() -> None:
    workspace_id = uuid.uuid4()
    token = create_access_token({"workspace_id": str(workspace_id)})
    assert workspace_from_token(token) == workspace_id


@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "not-a-jwt",
        create_access_token({"sub": "user-1"}),
        create_access_token({"workspace_id": "not-a-uuid"}),
    ],
)
def test_workspace_from_token_invalid_variants(token: str | None) -> None:
    assert workspace_from_token(token) is None


# --- route_message (fan-out desde Redis) -----------------------------------


async def test_route_message_isolates_workspace() -> None:
    conn_manager = ConnectionManager()
    ws_target, ws_other = FakeWebSocket(), FakeWebSocket()
    target, other = uuid.uuid4(), uuid.uuid4()
    await conn_manager.connect(ws_target, target)  # type: ignore[arg-type]
    await conn_manager.connect(ws_other, other)  # type: ignore[arg-type]

    raw = json.dumps({"type": "webhook.event", "workspace_id": str(target)})
    sent = await route_message(conn_manager, raw)

    assert sent == 1
    assert ws_target.sent[0]["type"] == "webhook.event"
    assert ws_other.sent == []


@pytest.mark.parametrize(
    "raw",
    [
        "not json {{{",
        json.dumps(["a", "list"]),
        json.dumps({"type": "x"}),
        json.dumps({"type": "x", "workspace_id": "not-a-uuid"}),
        b"",
        None,
    ],
)
async def test_route_message_skips_invalid_payloads(raw: object) -> None:
    conn_manager = ConnectionManager()
    ws = FakeWebSocket()
    await conn_manager.connect(ws, uuid.uuid4())  # type: ignore[arg-type]

    sent = await route_message(conn_manager, raw)

    assert sent == 0
    assert ws.sent == []


# --- backoff ----------------------------------------------------------------


def test_backoff_delay_within_bounds() -> None:
    for attempt in range(12):
        result = backoff_delay(attempt)
        cap = min(30.0, 0.5 * 2**attempt)
        assert cap * 0.5 <= result <= cap


# --- Endpoint /ws/telemetry -------------------------------------------------


def test_ws_connect_without_token_rejected(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/telemetry"):
            pass
    assert exc_info.value.code == 4401


def test_ws_connect_with_invalid_token_rejected(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/telemetry?token=not-a-jwt"):
            pass
    assert exc_info.value.code == 4401


def test_ws_connect_with_non_uuid_claim_rejected(client: TestClient) -> None:
    token = create_access_token({"workspace_id": "nope"})
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/ws/telemetry?token={token}"):
            pass
    assert exc_info.value.code == 4401


def test_ws_connect_valid_token_receives_connected_frame(client: TestClient) -> None:
    workspace_id = uuid.uuid4()
    token = create_access_token({"workspace_id": str(workspace_id)})

    with client.websocket_connect(f"/ws/telemetry?token={token}") as session:
        frame = json.loads(session.receive_text())
        assert frame["type"] == "connected"
        assert frame["workspace_id"] == str(workspace_id)
        assert "pulseops:telemetry" in frame["channels"]
        assert manager.stats() == {str(workspace_id): 1}

    # la desconexión limpia retira el socket de la sala
    deadline = time.monotonic() + 1.0
    while manager.stats() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert manager.stats() == {}


def test_ws_ping_pong_roundtrip(client: TestClient) -> None:
    token = create_access_token({"workspace_id": str(uuid.uuid4())})

    with client.websocket_connect(f"/ws/telemetry?token={token}") as session:
        assert json.loads(session.receive_text())["type"] == "connected"

        session.send_text(json.dumps({"type": "ping"}))
        frame = json.loads(session.receive_text())
        assert frame["type"] == "pong"

        session.send_text("this is not json")
        session.send_text(json.dumps(["also", "ignored"]))
        session.send_text(json.dumps({"type": "unknown"}))
        session.send_text(json.dumps({"type": "ping"}))
        assert json.loads(session.receive_text()) == {"type": "pong"}


def test_ws_isolation_between_authenticated_clients(client: TestClient) -> None:
    ws_a, ws_b = uuid.uuid4(), uuid.uuid4()
    token_a = create_access_token({"workspace_id": str(ws_a)})
    token_b = create_access_token({"workspace_id": str(ws_b)})

    with client.websocket_connect(f"/ws/telemetry?token={token_a}") as session_a:
        assert json.loads(session_a.receive_text())["type"] == "connected"
        with client.websocket_connect(f"/ws/telemetry?token={token_b}") as session_b:
            assert json.loads(session_b.receive_text())["type"] == "connected"
            assert manager.stats() == {str(ws_a): 1, str(ws_b): 1}

            # el evento se inyecta en el event loop donde vive la sesión A
            message = {"type": "monitor.probe", "latency_ms": 12.5, "workspace_id": str(ws_a)}
            sent = session_a.portal.call(manager.send_to_workspace, ws_a, message)
            assert sent == 1

            frame = json.loads(session_a.receive_text())
            assert frame == message
