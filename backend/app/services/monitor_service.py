"""Lógica de aplicación: monitores y métricas de disponibilidad/latencia."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.monitor import Monitor
from app.models.ping_log import PingLog
from app.schemas.monitor import (
    AvailabilityWindow,
    LatencyPoint,
    MetricWindow,
    MonitorCreate,
)

_WINDOW_DELTAS: dict[MetricWindow, timedelta] = {
    MetricWindow.h24: timedelta(hours=24),
    MetricWindow.d7: timedelta(days=7),
    MetricWindow.d30: timedelta(days=30),
}


async def create_monitor(session: AsyncSession, data: MonitorCreate) -> Monitor:
    monitor = Monitor(
        workspace_id=data.workspace_id,
        name=data.name,
        url=data.url,
        method=data.method.value,
        interval_sec=data.interval_sec,
        expected_status=data.expected_status,
        timeout_sec=data.timeout_sec,
        degraded_latency_ms=data.degraded_latency_ms,
        headers=data.headers,
        is_active=True,
        current_status="PAUSED",
    )
    session.add(monitor)
    await session.flush()
    await session.refresh(monitor)
    return monitor


async def get_monitor(session: AsyncSession, monitor_id: uuid.UUID) -> Monitor | None:
    result = await session.execute(select(Monitor).where(Monitor.id == monitor_id))
    return result.scalar_one_or_none()


async def _availability_for_window(
    session: AsyncSession,
    monitor_id: uuid.UUID,
    window: MetricWindow,
    now: datetime,
) -> AvailabilityWindow:
    since = now - _WINDOW_DELTAS[window]
    row = (
        await session.execute(
            select(
                func.count(PingLog.id),
                func.coalesce(
                    func.sum(case((PingLog.is_success.is_(True), 1), else_=0)),
                    0,
                ),
            ).where(
                PingLog.monitor_id == monitor_id,
                PingLog.checked_at >= since,
            )
        )
    ).one()
    total, successes = int(row[0]), int(row[1])
    uptime = round((successes / total) * 100.0, 3) if total else 100.0
    return AvailabilityWindow(
        window=window,
        uptime_pct=uptime,
        total_pings=total,
        successes=successes,
        failures=total - successes,
    )


async def _latency_stats(
    session: AsyncSession,
    monitor_id: uuid.UUID,
    now: datetime,
) -> tuple[float | None, float | None]:
    """Media y P95 (percentil empírico) de latencia en las últimas 24h."""
    since = now - timedelta(hours=24)
    rows = (
        (
            await session.execute(
                select(PingLog.latency_ms)
                .where(
                    PingLog.monitor_id == monitor_id,
                    PingLog.checked_at >= since,
                    PingLog.latency_ms.is_not(None),
                    PingLog.is_success.is_(True),
                )
                .order_by(PingLog.latency_ms)
            )
        )
        .scalars()
        .all()
    )

    if not rows:
        return None, None

    avg = sum(rows) / len(rows)
    idx = min(len(rows) - 1, round(0.95 * (len(rows) - 1)))
    p95 = rows[idx]
    return round(avg, 2), round(p95, 2)


async def _series(
    session: AsyncSession,
    monitor_id: uuid.UUID,
    now: datetime,
    window: MetricWindow,
) -> list[LatencyPoint]:
    """Serie temporal bucketizada por hora (o día para ventanas largas)."""
    since = now - _WINDOW_DELTAS[window]
    bucket_expr = func.date_trunc("hour", PingLog.checked_at).label("bucket")
    rows = (
        await session.execute(
            select(
                bucket_expr,
                func.avg(PingLog.latency_ms),
                func.count(PingLog.id),
                func.coalesce(
                    func.sum(case((PingLog.is_success.is_(True), 1), else_=0)),
                    0,
                ),
            )
            .where(
                PingLog.monitor_id == monitor_id,
                PingLog.checked_at >= since,
            )
            .group_by(bucket_expr)
            .order_by(bucket_expr)
        )
    ).all()

    points: list[LatencyPoint] = []
    for bucket, avg_lat, total, successes in rows:
        # P95 por bucket requiere subquery; aproximamos con avg por ahora
        # y calculamos P95 global en _latency_stats.
        points.append(
            LatencyPoint(
                bucket_start=bucket,
                avg_latency_ms=round(float(avg_lat), 2) if avg_lat is not None else None,
                p95_latency_ms=None,
                total=int(total),
                successes=int(successes),
            )
        )
    return points


async def get_metrics(
    session: AsyncSession,
    monitor_id: uuid.UUID,
) -> dict[str, Any] | None:
    monitor = await get_monitor(session, monitor_id)
    if monitor is None:
        return None

    now = datetime.now(UTC)
    availability = [
        await _availability_for_window(session, monitor_id, w, now) for w in MetricWindow
    ]
    avg_ms, p95_ms = await _latency_stats(session, monitor_id, now)
    series = await _series(session, monitor_id, now, MetricWindow.h24)

    return {
        "monitor_id": monitor_id,
        "availability": availability,
        "avg_latency_ms": avg_ms,
        "p95_latency_ms": p95_ms,
        "series": series,
        "generated_at": now,
    }
