"""Health, models, system state and analysis settings."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.db.enums import ModelTask
from app.schemas.common import Wire
from app.schemas.recordings import AnalysisStep, AnalyzeOptions, EngineStep

CheckState = Literal["ok", "fail"]
DEFAULT_STEPS: tuple[AnalysisStep, ...] = ("vad", "diarization", "features", "quality", "embed")


class Health(BaseModel):
    status: Literal["ok"]


class Check(BaseModel):
    status: CheckState
    detail: str | None = None


class Readiness(BaseModel):
    status: CheckState
    checks: dict[str, Check]


class ModelInfo(BaseModel):
    key: str
    task: ModelTask
    revision: str | None = None
    state: Literal["absent", "idle", "loading", "loaded"]
    vram_gb: float
    licence: str


class Gpu(BaseModel):
    index: int
    name: str
    memory_total_mb: int
    memory_used_mb: int


class Worker(BaseModel):
    name: str
    queues: list[str]
    active: int


class Disk(BaseModel):
    path: str
    free_bytes: int
    total_bytes: int


class SystemInfo(BaseModel):
    version: str
    gpus: list[Gpu]
    workers: list[Worker]
    disks: list[Disk]


class Limits(BaseModel):
    """The request bounds a client needs before it sends; each is enforced by its route."""

    max_excerpt_s: float
    max_measure_s: float
    max_clip_s: float
    max_search_limit: int
    max_question_chars: int
    max_bulk_delete: int


class AnalysisSettings(Wire):
    """Defaults that upload and `/analyze` read."""

    auto_analyze: bool = True
    steps: list[AnalysisStep] = Field(default_factory=lambda: list(DEFAULT_STEPS))
    options: AnalyzeOptions = Field(default_factory=AnalyzeOptions)
    # Steps the audio engine offers that this app does not leave to it. One the app has a model for
    # runs here instead.
    engine_steps_off: list[EngineStep] = Field(default_factory=list)
