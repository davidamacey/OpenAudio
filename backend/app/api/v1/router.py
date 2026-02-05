"""
OpenAudio API v1 Router

Main router that includes all API endpoint modules.
"""

from fastapi import APIRouter

from app.api.v1 import (
    analysis,
    collections,
    export,
    files,
    plugin,
    speakers,
    tasks,
)

# Create main API router
api_router = APIRouter()

# Include sub-routers
api_router.include_router(
    collections.router,
    prefix="/collections",
    tags=["Collections"],
)

api_router.include_router(
    files.router,
    prefix="/files",
    tags=["Files"],
)

api_router.include_router(
    analysis.router,
    prefix="/analysis",
    tags=["Analysis"],
)

api_router.include_router(
    speakers.router,
    prefix="/speakers",
    tags=["Speakers"],
)

api_router.include_router(
    export.router,
    prefix="/export",
    tags=["Export"],
)

api_router.include_router(
    tasks.router,
    prefix="/tasks",
    tags=["Tasks"],
)

api_router.include_router(
    plugin.router,
    prefix="/plugin",
    tags=["Plugin API"],
)
