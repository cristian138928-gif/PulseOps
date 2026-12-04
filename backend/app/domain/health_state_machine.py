"""Máquina de estados de salud de un monitor.

Dominio puro: solo stdlib (enum/dataclass/typing). No importa FastAPI,
SQLAlchemy, asyncpg, Redis ni httpx — la orquestación vive en ``app/engine``
y la persistencia en ``app/services``.
"""

import enum
from dataclasses import dataclass


class HealthState(str, enum.Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"
    PAUSED = "PAUSED"


class IncidentAction(str, enum.Enum):
    NONE = "NONE"
    OPEN = "OPEN"
    RESOLVE = "RESOLVE"


@dataclass(frozen=True)
class ProbeOutcome:
    """Resultado normalizado de un sondeo HTTP individual."""

    is_success: bool
    status_code: int | None = None
    latency_ms: float | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class HealthEvaluation:
    """Transición calculada: nuevo estado, contador e incidencia a aplicar."""

    new_state: HealthState
    consecutive_failures: int
    incident_action: IncidentAction


def evaluate_health(
    current_state: HealthState,
    outcome: ProbeOutcome,
    *,
    consecutive_failures: int = 0,
    failure_threshold: int = 3,
    degraded_latency_ms: int | None = None,
    has_open_incident: bool = False,
) -> HealthEvaluation:
    """Evalúa un resultado de sondeo contra la máquina de estados.

    Reglas:
    - ``PAUSED`` es inmutable: el motor no sondea pausados y la máquina lo garantiza.
    - Fallo por debajo del umbral → ``DEGRADED`` (sin incidente).
    - Fallo que alcanza/cruza ``failure_threshold`` → ``DOWN`` + ``OPEN``
      (solo si aún no hay incidente abierto).
    - Éxito → contador a 0 y ``RESOLVE`` si había incidente abierto; el estado
      es ``DEGRADED`` si la latencia supera ``degraded_latency_ms``, si no ``HEALTHY``.
    """
    if failure_threshold < 1:
        raise ValueError("failure_threshold must be >= 1")
    if consecutive_failures < 0:
        raise ValueError("consecutive_failures must be >= 0")

    if current_state is HealthState.PAUSED:
        return HealthEvaluation(HealthState.PAUSED, consecutive_failures, IncidentAction.NONE)

    if not outcome.is_success:
        failures = consecutive_failures + 1
        if failures >= failure_threshold:
            action = IncidentAction.NONE if has_open_incident else IncidentAction.OPEN
            return HealthEvaluation(HealthState.DOWN, failures, action)
        return HealthEvaluation(HealthState.DEGRADED, failures, IncidentAction.NONE)

    is_degraded = (
        degraded_latency_ms is not None
        and outcome.latency_ms is not None
        and outcome.latency_ms > degraded_latency_ms
    )
    new_state = HealthState.DEGRADED if is_degraded else HealthState.HEALTHY
    action = IncidentAction.RESOLVE if has_open_incident else IncidentAction.NONE
    return HealthEvaluation(new_state, 0, action)
