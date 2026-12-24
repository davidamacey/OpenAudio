"""Health (liveness and readiness), models, system state and analysis settings."""

from __future__ import annotations

from fastapi import APIRouter, Response
from fastapi.concurrency import run_in_threadpool

from app.api.deps import Config, Db, Store
from app.schemas.common import MAX_BULK_DELETE
from app.schemas.system import (
    AnalysisSettings,
    Health,
    Limits,
    ModelInfo,
    Readiness,
    SystemInfo,
)
from app.schemas.understanding import (
    MAX_CLIP_S,
    MAX_EXCERPT_S,
    MAX_MEASURE_S,
    MAX_QUESTION_CHARS,
    MAX_SEARCH_LIMIT,
)
from app.services import system

health_router = APIRouter(prefix="/health", tags=["system"])
router = APIRouter(tags=["system"])


@health_router.get("")
async def health() -> Health:
    return Health(status="ok")


@health_router.get("/ready", responses={503: {"model": Readiness}})
async def ready(settings: Config, store: Store, response: Response) -> Readiness:
    result = await run_in_threadpool(system.readiness, settings, store)
    if result.status == "fail":
        response.status_code = 503
    return result


@router.get("/models")
def list_models(settings: Config) -> list[ModelInfo]:
    return system.models(settings)


@router.get("/system")
def system_info(settings: Config) -> SystemInfo:
    return system.system_info(settings)


@router.get("/limits")
async def limits() -> Limits:
    return Limits(
        max_excerpt_s=MAX_EXCERPT_S,
        max_measure_s=MAX_MEASURE_S,
        max_clip_s=MAX_CLIP_S,
        max_search_limit=MAX_SEARCH_LIMIT,
        max_question_chars=MAX_QUESTION_CHARS,
        max_bulk_delete=MAX_BULK_DELETE,
    )


@router.get("/settings")
def get_settings(db: Db) -> AnalysisSettings:
    return system.analysis_settings(db)


@router.put("/settings")
def put_settings(db: Db, body: AnalysisSettings) -> AnalysisSettings:
    return system.save_analysis_settings(db, body)
