"""Router v1: agrupa todos los endpoints REST."""

from fastapi import APIRouter

from app.api.v1.endpoints import monitors, public_hooks

api_router = APIRouter()
api_router.include_router(monitors.router)
api_router.include_router(public_hooks.router)
