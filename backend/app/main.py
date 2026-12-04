"""PulseOps — FastAPI application entrypoint (puerto 8003)."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.api.ws.telemetry_ws import router as ws_router
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: motor de health-checks + listener Redis del WebSocket
    from app.api.ws.connection_manager import manager
    from app.api.ws.telemetry_ws import redis_listener
    from app.engine.scheduler import scheduler_loop

    scheduler_task = asyncio.create_task(scheduler_loop(), name="pulseops-scheduler")
    listener_task = asyncio.create_task(redis_listener(), name="pulseops-ws-listener")
    try:
        yield
    finally:
        # Shutdown en orden: listener Redis → sockets WS → scheduler → engine
        listener_task.cancel()
        try:
            await listener_task
        except asyncio.CancelledError:
            pass

        await manager.shutdown()

        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass

        from app.core.database import engine

        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5175", "http://127.0.0.1:5175"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)
app.include_router(ws_router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}
