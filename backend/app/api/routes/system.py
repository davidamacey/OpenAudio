"""Health (liveness and readiness), models, system state and analysis settings."""

from __future__ import annotations

from fastapi import APIRouter, Response
from fastapi.concurrency import run_in_threadpool

from app.api.deps import Config, Db, Store
from app.schemas.system import AnalysisSettings, Health, ModelInfo, Readiness, SystemInfo
from app.services import system

health_router = APIRouter(prefix="/health", tags=["system"])
router = APIRouter(tags=["system"])


@health_router.get("")
async def health() -> Health:
    return Health(status="ok")


@health_router.get("/ready", responses={503: {"model": Readiness}})
async def ready(settings: Config, store: Store, response: Response) -> Readiness:
    result = await run_in_threadpool(system.readiness, settings, store)
    if result.status != "ok":
        response.status_code = 503
    return result


@router.get("/models")
def list_models(settings: Config) -> list[ModelInfo]:
    return system.models(settings)


@router.get("/system")
def system_info(settings: Config) -> SystemInfo:
    return system.system_info(settings)


@router.get("/settings")
def get_settings(db: Db) -> AnalysisSettings:
    return system.analysis_settings(db)


@router.put("/settings")
def put_settings(db: Db, body: AnalysisSettings) -> AnalysisSettings:
    return system.save_analysis_settings(db, body)
