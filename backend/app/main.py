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
    - Startup: Ensure OpenSearch indices exist, initialize services
    - Shutdown: Cleanup resources, close connections
    """
    # Startup
    logger.info("Starting OpenAudio Backend...")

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
    version="1.0.0",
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
        "version": "1.0.0",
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


@app.get("/", tags=["Root"])
async def root() -> dict:
    """
    Root endpoint.

    Returns basic API information.
    """
    return {
        "name": "OpenAudio API",
        "version": "1.0.0",
        "description": "AI-powered audio analysis platform",
        "docs": "/docs" if settings.DEBUG else "Documentation disabled in production",
    }


# Include API router
app.include_router(api_router, prefix="/api/v1")
