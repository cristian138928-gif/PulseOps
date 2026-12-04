"""Pruebas unitarias de la máquina de estados de salud (dominio puro)."""

import ast
from pathlib import Path

import pytest

from app.domain.health_state_machine import (
    HealthState,
    IncidentAction,
    ProbeOutcome,
    evaluate_health,
)

THRESHOLD = 3


def success(latency_ms: float | None = 50.0) -> ProbeOutcome:
    return ProbeOutcome(is_success=True, status_code=200, latency_ms=latency_ms)


def failure(error_message: str = "connection refused") -> ProbeOutcome:
    return ProbeOutcome(is_success=False, status_code=None, error_message=error_message)


class TestSuccessTransitions:
    def test_success_returns_healthy(self) -> None:
        result = evaluate_health(HealthState.HEALTHY, success(), failure_threshold=THRESHOLD)
        assert result.new_state is HealthState.HEALTHY
        assert result.consecutive_failures == 0
        assert result.incident_action is IncidentAction.NONE

    def test_success_above_degraded_latency_returns_degraded(self) -> None:
        result = evaluate_health(
            HealthState.HEALTHY,
            success(latency_ms=250.0),
            failure_threshold=THRESHOLD,
            degraded_latency_ms=200,
        )
        assert result.new_state is HealthState.DEGRADED
        assert result.consecutive_failures == 0
        assert result.incident_action is IncidentAction.NONE

    def test_success_exactly_at_degraded_latency_is_healthy(self) -> None:
        result = evaluate_health(
            HealthState.HEALTHY,
            success(latency_ms=200.0),
            failure_threshold=THRESHOLD,
            degraded_latency_ms=200,
        )
        assert result.new_state is HealthState.HEALTHY

    def test_success_without_degraded_setting_ignores_latency(self) -> None:
        result = evaluate_health(
            HealthState.HEALTHY,
            success(latency_ms=9_999.0),
            failure_threshold=THRESHOLD,
            degraded_latency_ms=None,
        )
        assert result.new_state is HealthState.HEALTHY


class TestFailureBelowThreshold:
    """Fallo por debajo del umbral → DEGRADED y sin incidente (cobertura explícita)."""

    @pytest.mark.parametrize("failures_so_far", [0, 1])
    def test_failure_below_threshold_is_degraded(self, failures_so_far: int) -> None:
        result = evaluate_health(
            HealthState.HEALTHY,
            failure(),
            consecutive_failures=failures_so_far,
            failure_threshold=THRESHOLD,
        )
        assert result.new_state is HealthState.DEGRADED
        assert result.consecutive_failures == failures_so_far + 1
        assert result.consecutive_failures < THRESHOLD
        assert result.incident_action is IncidentAction.NONE

    def test_failure_below_threshold_keeps_degraded_state(self) -> None:
        result = evaluate_health(
            HealthState.DEGRADED,
            failure(),
            consecutive_failures=1,
            failure_threshold=THRESHOLD,
        )
        assert result.new_state is HealthState.DEGRADED
        assert result.consecutive_failures == 2
        assert result.incident_action is IncidentAction.NONE


class TestFailureAtThreshold:
    def test_reaching_threshold_marks_down_and_opens_incident(self) -> None:
        result = evaluate_health(
            HealthState.DEGRADED,
            failure(),
            consecutive_failures=2,
            failure_threshold=THRESHOLD,
        )
        assert result.new_state is HealthState.DOWN
        assert result.consecutive_failures == THRESHOLD
        assert result.incident_action is IncidentAction.OPEN

    def test_down_with_open_incident_does_not_reopen(self) -> None:
        result = evaluate_health(
            HealthState.DOWN,
            failure(),
            consecutive_failures=THRESHOLD,
            failure_threshold=THRESHOLD,
            has_open_incident=True,
        )
        assert result.new_state is HealthState.DOWN
        assert result.incident_action is IncidentAction.NONE

    def test_threshold_one_opens_on_first_failure(self) -> None:
        result = evaluate_health(
            HealthState.HEALTHY,
            failure(),
            consecutive_failures=0,
            failure_threshold=1,
        )
        assert result.new_state is HealthState.DOWN
        assert result.incident_action is IncidentAction.OPEN


class TestRecovery:
    def test_success_with_open_incident_resolves(self) -> None:
        result = evaluate_health(
            HealthState.DOWN,
            success(),
            consecutive_failures=THRESHOLD,
            failure_threshold=THRESHOLD,
            has_open_incident=True,
        )
        assert result.new_state is HealthState.HEALTHY
        assert result.consecutive_failures == 0
        assert result.incident_action is IncidentAction.RESOLVE

    def test_slow_success_resolves_incident_but_stays_degraded(self) -> None:
        result = evaluate_health(
            HealthState.DOWN,
            success(latency_ms=500.0),
            consecutive_failures=THRESHOLD,
            failure_threshold=THRESHOLD,
            degraded_latency_ms=100,
            has_open_incident=True,
        )
        assert result.new_state is HealthState.DEGRADED
        assert result.incident_action is IncidentAction.RESOLVE

    def test_success_without_incident_does_not_resolve(self) -> None:
        result = evaluate_health(
            HealthState.DEGRADED,
            success(),
            consecutive_failures=2,
            failure_threshold=THRESHOLD,
            has_open_incident=False,
        )
        assert result.incident_action is IncidentAction.NONE


class TestPaused:
    @pytest.mark.parametrize("outcome", [success(), failure()])
    def test_paused_is_immutable(self, outcome: ProbeOutcome) -> None:
        result = evaluate_health(
            HealthState.PAUSED,
            outcome,
            consecutive_failures=2,
            failure_threshold=THRESHOLD,
            has_open_incident=True,
        )
        assert result.new_state is HealthState.PAUSED
        assert result.consecutive_failures == 2
        assert result.incident_action is IncidentAction.NONE


class TestSequence:
    def test_full_incident_lifecycle(self) -> None:
        state = HealthState.HEALTHY
        failures = 0
        has_open = False
        actions: list[IncidentAction] = []

        for _ in range(THRESHOLD):
            result = evaluate_health(
                state,
                failure(),
                consecutive_failures=failures,
                failure_threshold=THRESHOLD,
                has_open_incident=has_open,
            )
            state, failures = result.new_state, result.consecutive_failures
            actions.append(result.incident_action)
            if result.incident_action is IncidentAction.OPEN:
                has_open = True

        assert state is HealthState.DOWN
        assert failures == THRESHOLD
        assert actions == [IncidentAction.NONE, IncidentAction.NONE, IncidentAction.OPEN]

        recovered = evaluate_health(
            state,
            success(),
            consecutive_failures=failures,
            failure_threshold=THRESHOLD,
            has_open_incident=has_open,
        )
        assert recovered.new_state is HealthState.HEALTHY
        assert recovered.consecutive_failures == 0
        assert recovered.incident_action is IncidentAction.RESOLVE

    def test_counter_resets_after_success_then_failure_counts_from_one(self) -> None:
        result = evaluate_health(
            HealthState.DEGRADED,
            success(),
            consecutive_failures=2,
            failure_threshold=THRESHOLD,
        )
        assert result.consecutive_failures == 0

        next_result = evaluate_health(
            result.new_state,
            failure(),
            consecutive_failures=result.consecutive_failures,
            failure_threshold=THRESHOLD,
        )
        assert next_result.consecutive_failures == 1
        assert next_result.new_state is HealthState.DEGRADED


class TestValidation:
    def test_invalid_threshold_raises(self) -> None:
        with pytest.raises(ValueError, match="failure_threshold"):
            evaluate_health(HealthState.HEALTHY, success(), failure_threshold=0)

    def test_negative_failures_raises(self) -> None:
        with pytest.raises(ValueError, match="consecutive_failures"):
            evaluate_health(
                HealthState.HEALTHY,
                failure(),
                consecutive_failures=-1,
                failure_threshold=THRESHOLD,
            )


def test_domain_package_has_no_infrastructure_imports() -> None:
    """El dominio no puede depender de FastAPI, SQLAlchemy, asyncpg, Redis ni httpx."""
    forbidden = {"fastapi", "sqlalchemy", "asyncpg", "redis", "httpx", "aioredis"}
    domain_dir = Path(__file__).resolve().parents[1] / "app" / "domain"

    for path in domain_dir.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert not imported & forbidden, (
            f"{path.name} importa infraestructura: {imported & forbidden}"
        )
