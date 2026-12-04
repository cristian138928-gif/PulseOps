"""Persistencia de telemetría de sondeos y estado de monitores."""

import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.health_state_machine import HealthEvaluation, HealthState, ProbeOutcome
from app.models.monitor import Monitor, MonitorStatus
from app.models.ping_log import PingLog


async def record_ping(
    session: AsyncSession,
    monitor_id: uuid.UUID,
    outcome: ProbeOutcome,
    checked_at: datetime,
) -> PingLog:
    """Registra el resultado de un health-check en ``ping_logs``."""
    ping = PingLog(
        monitor_id=monitor_id,
        status_code=outcome.status_code,
        latency_ms=outcome.latency_ms,
        is_success=outcome.is_success,
        error_message=outcome.error_message,
        checked_at=checked_at,
    )
    session.add(ping)
    await session.flush()
    return ping


def update_monitor_state(monitor: Monitor, evaluation: HealthEvaluation) -> bool:
    """Aplica la transición de estado al monitor; True si el estado cambió."""
    new_status = MonitorStatus(evaluation.new_state.value)
    changed = monitor.current_status != new_status
    monitor.current_status = new_status
    return changed


def current_health_state(monitor: Monitor) -> HealthState:
    """Traduce el estado persistido del monitor al enum de dominio."""
    return HealthState(MonitorStatus(monitor.current_status).value)


def incident_cause(evaluation: HealthEvaluation) -> str:
    """Causa textual para un incidente recién abierto."""
    return f"{evaluation.consecutive_failures} fallos consecutivos (umbral alcanzado)"
