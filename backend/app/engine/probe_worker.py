"""Sonda HTTP concurrente con httpx + asyncio.Semaphore.

Mide la latencia con ``time.perf_counter()`` (alta resolución) y normaliza
cualquier resultado — éxito, status inesperado, timeout o error de conexión —
en un :class:`ProbeOutcome` de dominio.
"""

import asyncio
import time
import uuid
from dataclasses import dataclass, field

import httpx

from app.domain.health_state_machine import ProbeOutcome


@dataclass(frozen=True)
class ProbeTarget:
    """Descripción inmutable de lo que hay que sondear."""

    monitor_id: uuid.UUID
    url: str
    method: str = "GET"
    expected_status: int = 200
    timeout_sec: float = 10.0
    headers: dict[str, str] | None = field(default=None)


async def probe(
    client: httpx.AsyncClient,
    target: ProbeTarget,
    semaphore: asyncio.Semaphore,
) -> ProbeOutcome:
    """Ejecuta un health-check limitando la concurrencia con ``semaphore``."""
    async with semaphore:
        start = time.perf_counter()
        try:
            response = await client.request(
                target.method,
                target.url,
                headers=target.headers,
                timeout=target.timeout_sec,
            )
        except httpx.TimeoutException as exc:
            elapsed = (time.perf_counter() - start) * 1000.0
            return ProbeOutcome(
                is_success=False,
                status_code=None,
                latency_ms=None,
                error_message=f"timeout tras {elapsed:.1f} ms: {exc}",
            )
        except httpx.HTTPError as exc:
            return ProbeOutcome(
                is_success=False,
                status_code=None,
                latency_ms=None,
                error_message=f"{type(exc).__name__}: {exc}",
            )

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        is_success = response.status_code == target.expected_status
        return ProbeOutcome(
            is_success=is_success,
            status_code=response.status_code,
            latency_ms=round(elapsed_ms, 3),
            error_message=None
            if is_success
            else f"status {response.status_code}, esperado {target.expected_status}",
        )
