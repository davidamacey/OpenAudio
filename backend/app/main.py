"""
OpenAudio Backend - FastAPI Application

Main entry point for the OpenAudio API server.
Provides endpoints for audio analysis, speaker diarization, source separation,
sound event detection, and audio enhancement.
"""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.services.opensearch_service import ensure_indices_exist

# Configure logging
logging.basicConfig(
    level=logging.DEBUG if settings.DEBUG else logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan manager.

    Handles startup and shutdown events:
    - Startup: Run database migrations, ensure OpenSearch indices exist, initialize services
    - Shutdown: Cleanup resources, close connections
    """
    # Startup
    logger.info("Starting OpenAudio Backend...")
    logger.info(f"Authentication: {'ENABLED' if settings.AUTH_ENABLED else 'DISABLED (bypass mode)'}")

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

    # Backend no longer pre-loads ML models - all models are loaded in Celery workers
    # CLAP text embeddings are generated via Celery tasks on the embedding queue

    try:
        # Ensure OpenSearch indices exist
        logger.info("Ensuring OpenSearch indices exist...")
        ensure_indices_exist()
        logger.info("OpenSearch indices ready")
    except Exception as e:
        logger.warning(f"Failed to initialize OpenSearch indices: {e}")
        # Continue startup even if OpenSearch is unavailable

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


# Create FastAPI application
app = FastAPI(
    title="OpenAudio API",
    description="AI-powered audio analysis platform with speaker diarization, "
    "source separation, sound event detection, and audio enhancement.",
    version=settings.APP_VERSION,
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    openapi_url="/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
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
        health_status["database"] = f"error: {e!s}"
        health_status["status"] = "degraded"

    # Check Redis connection
    try:
        import redis

        r = redis.Redis.from_url(settings.CELERY_BROKER_URL)
        r.ping()
        health_status["redis"] = "connected"
    except Exception as e:
        health_status["redis"] = f"error: {e!s}"
        health_status["status"] = "degraded"

    # Check OpenSearch connection
    try:
        from app.services.opensearch_service import get_opensearch_client

        client = get_opensearch_client()
        if client:
            client.info()
            health_status["opensearch"] = "connected"
        else:
            health_status["opensearch"] = "not initialized"
            health_status["status"] = "degraded"
    except Exception as e:
        health_status["opensearch"] = f"error: {e!s}"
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
        health_status["minio"] = f"error: {e!s}"
        health_status["status"] = "degraded"

    return health_status


@app.get("/health/workers", tags=["Health"])
async def worker_health() -> dict:
    """
    Get Celery worker health and queue information.

    Returns which workers are online, their queues, and active task counts.
    Used by the frontend to show system status indicators.
    """
    workers_info = {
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

            workers_info["workers"].append({
                "name": worker_name,
                "queues": queue_names,
                "active_tasks": active_count,
                "reserved_tasks": reserved_count,
                "concurrency": worker_stats.get("pool", {}).get("max-concurrency", 0),
                "has_gpu": has_gpu,
                "status": "online",
            })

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
        "docs": "/docs" if settings.DEBUG else "Documentation disabled in production",
    }


# Include API router
app.include_router(api_router, prefix="/api/v1")
