"""The `/v1` tool surface for chat tools (Open WebUI): operations, jobs and outputs."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import AnyHttpUrl, BaseModel, Field, model_validator

from app.schemas.common import Wire

OperationId = Literal[
    "clean",
    "separate",
    "diarize",
    "transcribe",
    "tag",
    "emotion",
    "label",
    "trim",
    "split",
    "redact",
    "export",
    "describe",
    "ask",
    "quality",
    "sound_quality",
    "languages",
    "voice",
    "find",
]
ToolStatus = Literal["queued", "running", "succeeded", "failed", "cancelled"]
OutputKindName = Literal["audio", "labels", "archive", "report"]
FeedState = Literal["stopped", "loading", "ready", "unloading", "failed"]


class Operation(BaseModel):
    id: OperationId
    summary: str
    params: dict[str, Any]
    ready: bool
    reason: str | None = None


class Operations(BaseModel):
    operations: list[Operation]


class ToolJobRequest(Wire):
    """JSON form of `POST /v1/jobs`: exactly one of `source_url` or `recording_id`."""

    operation: OperationId
    params: dict[str, Any] = Field(default_factory=dict)
    source_url: AnyHttpUrl | None = None
    recording_id: UUID | None = None
    wait_s: float = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _one_source(self) -> ToolJobRequest:
        if (self.source_url is None) == (self.recording_id is None):
            raise ValueError("give exactly one of source_url or recording_id (or upload a file)")
        return self


class ToolUpload(Wire):
    """Form fields of a multipart `POST /v1/jobs` (the file travels beside them)."""

    operation: OperationId
    params: dict[str, Any] = Field(default_factory=dict)
    wait_s: float = Field(default=0, ge=0)


class ToolJobAccepted(BaseModel):
    job_id: UUID
    status: ToolStatus
    poll: str


class ToolRecording(BaseModel):
    id: UUID
    name: str
    url: str


class ToolOutput(BaseModel):
    id: UUID
    name: str
    kind: OutputKindName
    format: str
    media_type: str
    bytes: int
    url: str


class ToolJob(BaseModel):
    job_id: UUID
    operation: OperationId
    status: ToolStatus
    progress: float
    summary: str
    recording: ToolRecording | None = None
    outputs: list[ToolOutput]
    error: str | None = None


class FeedPool(BaseModel):
    """One GPU the workers use; sizes are null when no worker has reported them."""

    name: str
    gpu: int
    limit_mb: int | None = None
    used_mb: int | None = None


class FeedModel(BaseModel):
    """One model in the status feed (same shape as open_speakers' /v1/status, kind audio-processing)."""

    id: str
    name: str
    kind: str = "audio-processing"
    state: FeedState
    gpu: int | None
    vram_mb: int
    expected_load_s: float | None = None
    since: int | None = Field(default=None, description="Epoch seconds of the last state change")
    busy: bool
    available: bool = True
    reason: str | None = None
    source: str = "openaudio"
    capabilities: list[str]
    best_for: str


class StatusFeed(BaseModel):
    updated_at: int
    pools: list[FeedPool]
    models: list[FeedModel]
