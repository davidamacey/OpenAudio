"""Jobs and their outputs."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from app.db.enums import JobKind, JobStatus, OutputKind, RequestedVia


class Output(BaseModel):
    id: UUID
    name: str
    kind: OutputKind
    format: str
    media_type: str
    size_bytes: int
    recording_id: UUID | None = None
    download_url: str


class JobStep(BaseModel):
    id: UUID
    kind: JobKind
    status: JobStatus
    progress: float
    recording_id: UUID | None = None
    error: str | None = None
    waiting: str | None = None  # before its work begins: what for


class Job(BaseModel):
    id: UUID
    kind: JobKind
    status: JobStatus
    progress: float
    recording_id: UUID | None = None
    collection_id: UUID | None = None
    parent_id: UUID | None = None
    params: dict[str, Any]
    result: dict[str, Any]
    summary: str | None = None
    error: str | None = None
    waiting: str | None = None  # before its work begins: what for
    requested_via: RequestedVia
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    steps: list[JobStep]
    outputs: list[Output]
