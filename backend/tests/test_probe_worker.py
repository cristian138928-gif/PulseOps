"""Pruebas de la sonda HTTP concurrente (httpx + Semaphore + perf_counter)."""

import asyncio
import uuid

import httpx

from app.engine.probe_worker import ProbeTarget, probe


def make_target(**overrides: object) -> ProbeTarget:
    defaults: dict = {
        "monitor_id": uuid.uuid4(),
        "url": "https://example.com/health",
        "method": "GET",
        "expected_status": 200,
        "timeout_sec": 1.0,
    }
    defaults.update(overrides)
    return ProbeTarget(**defaults)  # type: ignore[arg-type]


async def test_successful_probe_measures_latency() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200)

    target = make_target()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        outcome = await probe(client, target, asyncio.Semaphore(1))

    assert outcome.is_success is True
    assert outcome.status_code == 200
    assert outcome.latency_ms is not None
    assert outcome.latency_ms >= 0
    assert outcome.latency_ms == round(outcome.latency_ms, 3)
    assert outcome.error_message is None


async def test_unexpected_status_is_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    target = make_target(expected_status=200)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        outcome = await probe(client, target, asyncio.Semaphore(1))

    assert outcome.is_success is False
    assert outcome.status_code == 503
    assert outcome.error_message is not None
    assert "503" in outcome.error_message


async def test_expected_custom_status_counts_as_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(201)

    target = make_target(expected_status=201)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        outcome = await probe(client, target, asyncio.Semaphore(1))

    assert outcome.is_success is True
    assert outcome.status_code == 201


async def test_connection_error_is_failure_with_message() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    target = make_target()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        outcome = await probe(client, target, asyncio.Semaphore(1))

    assert outcome.is_success is False
    assert outcome.status_code is None
    assert outcome.latency_ms is None
    assert outcome.error_message is not None
    assert "connection refused" in outcome.error_message


async def test_timeout_is_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    target = make_target()
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        outcome = await probe(client, target, asyncio.Semaphore(1))

    assert outcome.is_success is False
    assert outcome.status_code is None
    assert outcome.error_message is not None
    assert "timeout" in outcome.error_message.lower()


async def test_request_uses_target_method_and_headers() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["authorization"] = request.headers.get("authorization", "")
        return httpx.Response(200)

    target = make_target(method="POST", headers={"authorization": "Bearer token"})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        outcome = await probe(client, target, asyncio.Semaphore(1))

    assert outcome.is_success is True
    assert seen["method"] == "POST"
    assert seen["authorization"] == "Bearer token"


async def test_semaphore_limits_concurrency() -> None:
    current = 0
    max_seen = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal current, max_seen
        current += 1
        max_seen = max(max_seen, current)
        await asyncio.sleep(0.02)
        current -= 1
        return httpx.Response(200)

    semaphore = asyncio.Semaphore(3)
    targets = [make_target() for _ in range(10)]

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        results = await asyncio.gather(*(probe(client, t, semaphore) for t in targets))

    assert all(r.is_success for r in results)
    assert max_seen <= 3, f"semáforo violado: {max_seen} probes simultáneos"
    assert max_seen >= 2, f"conurrencia no utilizada: solo {max_seen} en paralelo"
