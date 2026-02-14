"""
OpenAudio Backend - FastAPI Application

Main entry point for the OpenAudio API server.
Provides endpoints for audio analysis, speaker diarization, source separation,
sound event detection, and audio enhancement.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from starlette.middleware.gzip import GZipMiddleware

from app.api.v1.router import api_router
from app.core.config import settings

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Rate limiter keyed by client IP, backed by Redis for persistence across restarts
limiter = Limiter(key_func=get_remote_address, storage_uri=settings.REDIS_URL)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan manager.

    Handles startup and shutdown events:
    - Startup: Run database migrations, initialize services
    - Shutdown: Cleanup resources, close connections
    """
    # Startup
    logger.info("Starting OpenAudio Backend...")
    logger.info(
        f"Authentication: {'ENABLED' if settings.AUTH_ENABLED else 'DISABLED (bypass mode)'}"
    )

    # Run database migrations
    try:
        from app.db.migrations import run_migrations

        run_migrations()
    except Exception as e:
        logger.error(f"Failed to run database migrations: {e}")
        raise

    # Create first admin user if none exist (skip when auth disabled)
    if settings.AUTH_ENABLED:
        try:
            from app.db.session import SessionLocal
            from app.services.auth_service import AuthService

            db = SessionLocal()
            try:
                auth_service = AuthService(db)
                auth_service.create_first_admin()
            finally:
                db.close()
        except Exception as e:
            logger.warning(f"Failed to create first admin: {e}")

    # Warn if JWT secret is still the default placeholder
    default_secret = "CHANGE_ME_auto_generated_on_install"  # noqa: S105  # nosec B105
    if settings.AUTH_ENABLED and default_secret == settings.JWT_SECRET_KEY:
        logger.critical(
            "JWT_SECRET_KEY is using the default placeholder! "
            "Set a strong secret in .env or environment variables before deploying."
        )

    # Backend no longer pre-loads ML models - all models are loaded in Celery workers

    logger.info("OpenAudio Backend started successfully")

    yield

    # Shutdown
    logger.info("Shutting down OpenAudio Backend...")

    # Cleanup ML model registry
    try:
        from app.ml.registry import model_registry

        model_registry.unload_all()
        logger.info("Unloaded all ML models")
    except Exception as e:
        logger.warning(f"Error unloading ML models: {e}")

    logger.info("OpenAudio Backend shutdown complete")


# Enable API docs in development or when DEBUG is set
_enable_docs = settings.DEBUG or settings.ENVIRONMENT != "production"

# Create FastAPI application
app = FastAPI(
    title="OpenAudio API",
    description="AI-powered audio analysis platform with speaker diarization, "
    "source separation, sound event detection, and audio enhancement.",
    version=settings.APP_VERSION,
    docs_url="/docs" if _enable_docs else None,
    redoc_url="/redoc" if _enable_docs else None,
    openapi_url="/openapi.json" if _enable_docs else None,
    lifespan=lifespan,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Compress large JSON responses (speaker segments, events, etc.)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
async def health_check() -> dict:
    """
    Health check endpoint.

    Returns the current health status of the API and its dependencies.
    """
    health_status = {
        "status": "healthy",
        "service": "openaudio-api",
        "version": settings.APP_VERSION,
    }

    # Check database connection
    try:
        from sqlalchemy import text

        from app.db.session import engine

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        health_status["database"] = "connected"
    except Exception as e:
        logger.debug("Health check: database error: %s", e)
        health_status["database"] = "unavailable"
        health_status["status"] = "degraded"

    # Check Redis connection
    try:
        import redis

        r = redis.Redis.from_url(settings.CELERY_BROKER_URL)
        r.ping()
        health_status["redis"] = "connected"
    except Exception as e:
        logger.debug("Health check: redis error: %s", e)
        health_status["redis"] = "unavailable"
        health_status["status"] = "degraded"

    # Check pgvector extension
    try:
        from sqlalchemy import text

        from app.db.session import engine

        with engine.connect() as conn:
            result = conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).fetchone()
            if result:
                health_status["pgvector"] = f"v{result[0]}"
            else:
                health_status["pgvector"] = "extension not installed"
                health_status["status"] = "degraded"
    except Exception as e:
        logger.debug("Health check: pgvector error: %s", e)
        health_status["pgvector"] = "unavailable"
        health_status["status"] = "degraded"

    # Check MinIO connection
    try:
        from app.services.minio_service import minio_service

        if minio_service.client:
            minio_service.client.list_buckets()
            health_status["minio"] = "connected"
        else:
            health_status["minio"] = "not initialized"
            health_status["status"] = "degraded"
    except Exception as e:
        logger.debug("Health check: minio error: %s", e)
        health_status["minio"] = "unavailable"
        health_status["status"] = "degraded"

    return health_status


@app.get("/health/workers", tags=["Health"])
async def worker_health() -> dict:
    """
    Get Celery worker health and queue information.

    Returns which workers are online, their queues, and active task counts.
    Used by the frontend to show system status indicators.
    """
    workers_info: dict[str, Any] = {
        "workers": [],
        "queues": {},
        "total_workers": 0,
        "gpu_available": False,
    }

    try:
        from app.core.celery import celery_app

        # Inspect active workers (short timeout to avoid blocking frontend)
        inspector = celery_app.control.inspect(timeout=1.0)

        # Get active queues per worker
        active_queues = inspector.active_queues() or {}
        active_tasks = inspector.active() or {}
        reserved_tasks = inspector.reserved() or {}
        stats = inspector.stats() or {}

        queue_summary = {}

        for worker_name, queues in active_queues.items():
            queue_names = [q["name"] for q in queues]
            active_count = len(active_tasks.get(worker_name, []))
            reserved_count = len(reserved_tasks.get(worker_name, []))
            worker_stats = stats.get(worker_name, {})

            # Check if this worker has GPU capabilities
            has_gpu = any(q in ("gpu", "sam", "embedding") for q in queue_names)
            if has_gpu:
                workers_info["gpu_available"] = True

            workers_info["workers"].append(
                {
                    "name": worker_name,
                    "queues": queue_names,
                    "active_tasks": active_count,
                    "reserved_tasks": reserved_count,
                    "concurrency": worker_stats.get("pool", {}).get("max-concurrency", 0),
                    "has_gpu": has_gpu,
                    "status": "online",
                }
            )

            for q in queue_names:
                if q not in queue_summary:
                    queue_summary[q] = {"workers": 0, "active": 0, "reserved": 0}
                queue_summary[q]["workers"] += 1
                queue_summary[q]["active"] += active_count
                queue_summary[q]["reserved"] += reserved_count

        workers_info["queues"] = queue_summary
        workers_info["total_workers"] = len(active_queues)

    except Exception as e:
        logger.warning(f"Failed to inspect Celery workers: {e}")
        workers_info["error"] = str(e)

    return workers_info


@app.get("/health/models", tags=["Health"])
async def model_health() -> dict:
    """Check which models are available and loadable."""
    try:
        from app.ml.registry import model_registry

        return model_registry.get_stats()
    except Exception as e:
        return {"error": str(e)}


@app.get("/", tags=["Root"])
async def root() -> dict:
    """
    Root endpoint.

    Returns basic API information.
    """
    return {
        "name": "OpenAudio API",
        "version": settings.APP_VERSION,
        "description": "AI-powered audio analysis platform",
        "docs": "/docs" if _enable_docs else "Documentation disabled in production",
    }


# Include API router
app.include_router(api_router, prefix="/api/v1")
