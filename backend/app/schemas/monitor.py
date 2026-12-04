import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MonitorStatusEnum(str, Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    DOWN = "DOWN"
    PAUSED = "PAUSED"


class HttpMethodEnum(str, Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"


class MonitorCreate(BaseModel):
    """Payload de creación de monitor HTTP."""

    workspace_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=1, max_length=2048)
    method: HttpMethodEnum = HttpMethodEnum.GET
    interval_sec: int = Field(default=60, ge=1, le=86400)
    expected_status: int = Field(default=200, ge=100, le=599)
    timeout_sec: float = Field(default=10.0, gt=0, le=120.0)
    degraded_latency_ms: int | None = Field(default=None, ge=1)
    headers: dict[str, str] | None = None

    @field_validator("url")
    @classmethod
    def validate_url_scheme(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("url must start with http:// or https://")
        return v


class MonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    url: str
    method: HttpMethodEnum
    interval_sec: int
    expected_status: int
    current_status: MonitorStatusEnum
    timeout_sec: float
    degraded_latency_ms: int | None = None
    headers: dict[str, str] | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class MetricWindow(str, Enum):
    h24 = "24h"
    d7 = "7d"
    d30 = "30d"


class LatencyPoint(BaseModel):
    bucket_start: datetime
    avg_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    total: int
    successes: int


class AvailabilityWindow(BaseModel):
    window: MetricWindow
    uptime_pct: float
    total_pings: int
    successes: int
    failures: int


class MetricsOut(BaseModel):
    monitor_id: uuid.UUID
    availability: list[AvailabilityWindow]
    avg_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    series: list[LatencyPoint]
    generated_at: datetime
