"""Cliente Redis asíncrono para Pub/Sub multi-instancia.

Los endpoints de hooks publican eventos de telemetría aquí;
el WebSocket server (futuro) se suscribe y retransmite.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import redis.asyncio as aioredis

from app.core.config import settings

# Canales de Pub/Sub
CHANNEL_TELEMETRY = "pulseops:telemetry"
CHANNEL_WEBHOOKS = "pulseops:webhooks"


def get_redis() -> aioredis.Redis:
    return aioredis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )


async def publish(channel: str, message: dict[str, Any]) -> int:
    """Publica un mensaje JSON en el canal indicado."""
    client = get_redis()
    try:
        return await client.publish(channel, json.dumps(message, default=str))
    finally:
        await client.aclose()


@asynccontextmanager
async def subscribe(channel: str) -> AsyncIterator[aioredis.Redis]:
    """Suscripción simple a un canal (para tests / consumidores puntuales)."""
    client = get_redis()
    pubsub = client.pubsub()
    await pubsub.subscribe(channel)
    try:
        yield pubsub
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.aclose()
        await client.aclose()
