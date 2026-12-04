"""Bucle de programación de health-checks: sondeo, persistencia y difusión.

Flujo por tick (1 s):
1. Consulta monitores activos y no pausados que deban sondearse (``interval_sec``).
2. Ejecuta los probes concurrentemente (semáforo compartido).
3. Por cada resultado: registra ``ping_logs``, evalúa la máquina de estados,
   actualiza el monitor, abre/cierra incidentes y publica telemetría en Redis.

La publicación en Redis es fire-and-forget: un fallo de Redis se loguea pero
nunca rompe el tick ni la persistencia. Los contadores de fallos consecutivos
viven en memoria (se reinician con el proceso; los incidentes abiertos persisten
en la base de datos).
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from redis.exceptions import RedisError
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redis import CHANNEL_TELEMETRY, publish
from app.domain.health_state_machine import IncidentAction, ProbeOutcome, evaluate_health
from app.engine.probe_worker import ProbeTarget, probe
from app.models.monitor import Monitor, MonitorStatus
from app.services import incident_service, telemetry_service

logger = logging.getLogger(__name__)

TICK_INTERVAL_SEC = 1.0

# Errores que no deben interrumpir el ciclo del motor.
_PUBLISH_ERRORS = (RedisError, ConnectionError, OSError, RuntimeError)


@dataclass(frozen=True)
class _MonitorSnapshot:
    """Datos del monitor extraídos de la sesión para no depender de objetos attached."""

    id: uuid.UUID
    workspace_id: uuid.UUID
    url: str
    method: str
    interval_sec: int
    expected_status: int
    timeout_sec: float
    degraded_latency_ms: int | None
    current_status: MonitorStatus


def _snapshot(monitor: Monitor) -> _MonitorSnapshot:
    return _MonitorSnapshot(
        id=monitor.id,
        workspace_id=monitor.workspace_id,
        url=monitor.url,
        method=str(monitor.method.value if hasattr(monitor.method, "value") else monitor.method),
        interval_sec=monitor.interval_sec,
        expected_status=monitor.expected_status,
        timeout_sec=monitor.timeout_sec,
        degraded_latency_ms=monitor.degraded_latency_ms,
        current_status=MonitorStatus(monitor.current_status),
    )


def _to_target(snapshot: _MonitorSnapshot) -> ProbeTarget:
    return ProbeTarget(
        monitor_id=snapshot.id,
        url=snapshot.url,
        method=snapshot.method,
        expected_status=snapshot.expected_status,
        timeout_sec=snapshot.timeout_sec,
    )


async def _load_due_monitors(
    deadlines: dict[uuid.UUID, float],
    failures: dict[uuid.UUID, int],
) -> list[_MonitorSnapshot]:
    """Monitores sondeables cuyo ``interval_sec`` venció; poda los eliminados."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Monitor).where(
                Monitor.is_active.is_(True),
                Monitor.current_status != MonitorStatus.PAUSED,
            )
        )
        snapshots = [_snapshot(monitor) for monitor in result.scalars().all()]

    now = time.monotonic()
    active_ids = {snap.id for snap in snapshots}
    for stale_id in set(deadlines) - active_ids:
        deadlines.pop(stale_id, None)
        failures.pop(stale_id, None)

    due: list[_MonitorSnapshot] = []
    for snap in snapshots:
        deadline = deadlines.get(snap.id)
        if deadline is None or now >= deadline:
            due.append(snap)
            deadlines[snap.id] = now + snap.interval_sec
    return due


async def _process_monitor(
    snapshot: _MonitorSnapshot,
    outcome: ProbeOutcome,
    checked_at: datetime,
    failures: dict[uuid.UUID, int],
) -> None:
    """Persiste ping + estado/incidentes y publica telemetría (fire-and-forget)."""
    try:
        async with AsyncSessionLocal() as session:
            monitor = await session.get(Monitor, snapshot.id)
            if (
                monitor is None
                or not monitor.is_active
                or MonitorStatus(monitor.current_status) is MonitorStatus.PAUSED
            ):
                return

            await telemetry_service.record_ping(session, monitor.id, outcome, checked_at)

            open_incident = await incident_service.get_open_incident(session, monitor.id)
            evaluation = evaluate_health(
                telemetry_service.current_health_state(monitor),
                outcome,
                consecutive_failures=failures.get(monitor.id, 0),
                failure_threshold=settings.incident_failure_threshold,
                degraded_latency_ms=monitor.degraded_latency_ms,
                has_open_incident=open_incident is not None,
            )
            failures[monitor.id] = evaluation.consecutive_failures
            changed = telemetry_service.update_monitor_state(monitor, evaluation)

            if evaluation.incident_action is IncidentAction.OPEN:
                await incident_service.open_incident(
                    session,
                    monitor,
                    telemetry_service.incident_cause(evaluation),
                )
            elif evaluation.incident_action is IncidentAction.RESOLVE:
                await incident_service.resolve_open_incident(session, monitor.id)

            await session.commit()
    except Exception:
        logger.exception("post-probe processing failed for monitor %s", snapshot.id)
        return

    try:
        await publish(
            CHANNEL_TELEMETRY,
            {
                "type": "monitor.probe",
                "monitor_id": str(snapshot.id),
                "workspace_id": str(snapshot.workspace_id),
                "checked_at": checked_at.isoformat(),
                "status_code": outcome.status_code,
                "latency_ms": outcome.latency_ms,
                "is_success": outcome.is_success,
                "error_message": outcome.error_message,
                "state": evaluation.new_state.value,
                "state_changed": changed,
                "incident_action": evaluation.incident_action.value,
            },
        )
    except _PUBLISH_ERRORS as exc:
        logger.warning("telemetry pub/sub failed for monitor %s: %s", snapshot.id, exc)


async def _tick(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    deadlines: dict[uuid.UUID, float],
    failures: dict[uuid.UUID, int],
) -> None:
    due = await _load_due_monitors(deadlines, failures)
    if not due:
        return

    results = await asyncio.gather(
        *(probe(client, _to_target(snapshot), semaphore) for snapshot in due),
        return_exceptions=True,
    )

    checked_at = datetime.now(UTC)
    for snapshot, result in zip(due, results, strict=True):
        if isinstance(result, BaseException):
            logger.error("probe crashed for monitor %s: %r", snapshot.id, result)
            outcome = ProbeOutcome(
                is_success=False,
                error_message=f"probe error: {type(result).__name__}: {result}",
            )
        else:
            outcome = result
        await _process_monitor(snapshot, outcome, checked_at, failures)


async def scheduler_loop() -> None:
    """Bucle infinito del motor; se cancela con ``task.cancel()`` en el shutdown."""
    deadlines: dict[uuid.UUID, float] = {}
    failures: dict[uuid.UUID, int] = {}
    semaphore = asyncio.Semaphore(max(1, settings.probe_concurrency))
    logger.info(
        "scheduler started (concurrency=%s, failure_threshold=%s, tick=%ss)",
        settings.probe_concurrency,
        settings.incident_failure_threshold,
        TICK_INTERVAL_SEC,
    )

    try:
        async with httpx.AsyncClient() as client:
            while True:
                started = time.monotonic()
                try:
                    await _tick(client, semaphore, deadlines, failures)
                except Exception:
                    logger.exception("scheduler tick failed")
                elapsed = time.monotonic() - started
                await asyncio.sleep(max(0.0, TICK_INTERVAL_SEC - elapsed))
    except asyncio.CancelledError:
        logger.info("scheduler stopped")
        raise
