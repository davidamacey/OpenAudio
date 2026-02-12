"""
OpenAudio API v1 Router

Main router that includes all API endpoint modules.
"""

from fastapi import APIRouter, Depends

from app.api.v1 import (
    analysis,
    auth,
    collections,
    export,
    files,
    plugin,
    settings,
    speakers,
    tasks,
)
from app.api.v1.deps import get_optional_user
from app.core.config import settings as app_settings

# Create main API router
api_router = APIRouter()

# Auth router (public - no authentication required)
api_router.include_router(
    auth.router,
    prefix="/auth",
    tags=["Authentication"],
)

# Protected routers - auth enforced only when AUTH_ENABLED=true
auth_deps = [Depends(get_optional_user)] if app_settings.AUTH_ENABLED else []

api_router.include_router(
    collections.router,
    prefix="/collections",
    tags=["Collections"],
    dependencies=auth_deps,
)

api_router.include_router(
    files.router,
    prefix="/files",
    tags=["Files"],
    dependencies=auth_deps,
)

api_router.include_router(
    analysis.router,
    prefix="/analysis",
    tags=["Analysis"],
    dependencies=auth_deps,
)

api_router.include_router(
    speakers.router,
    prefix="/speakers",
    tags=["Speakers"],
    dependencies=auth_deps,
)

api_router.include_router(
    export.router,
    prefix="/export",
    tags=["Export"],
    dependencies=auth_deps,
)

api_router.include_router(
    tasks.router,
    prefix="/tasks",
    tags=["Tasks"],
    dependencies=auth_deps,
)

api_router.include_router(
    settings.router,
    prefix="/settings",
    tags=["Settings"],
    dependencies=auth_deps,
)

api_router.include_router(
    plugin.router,
    prefix="/plugin",
    tags=["Plugin API"],
    dependencies=auth_deps,
)
