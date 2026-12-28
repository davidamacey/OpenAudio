"""Health, models, system state and analysis settings."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.db.enums import ModelTask
from app.schemas.common import Wire
from app.schemas.recordings import AnalysisStep, AnalyzeOptions, EngineStep

# `fail`: the app cannot do its own work (503). `degraded`: it serves, and some analysis is off or waits.
CheckState = Literal["ok", "degraded", "fail"]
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


class EngineInfo(BaseModel):
    """One audio engine of this install, as it describes itself."""

    name: Literal["main", "sound"]  # `sound`: the second one, which only makes files
    shared: bool  # it is that of an OpenTranscribe stack, which manages its models
    answers: bool
    problem: str | None = None  # why it does not answer; the rest is then not known
    version: str | None = None
    card: str | None = None  # null without one
    memory_total_mb: int | None = None
    serves: list[EngineStep | Literal["enhance", "separation"]]
    loaded_models: list[str]
    queued: int  # requests that wait for their turn in it


class SystemInfo(BaseModel):
    version: str
    gpus: list[Gpu]
    engines: list[EngineInfo]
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
    # Steps of the audio engine that are switched off: with an engine they run nowhere, and a request for
    # one is answered `switched_off`.
    engine_steps_off: list[EngineStep] = Field(default_factory=list)
