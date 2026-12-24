"""Work on a recording: analyze, clean, separate, trim, split, redact; and batches over many."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import Db
from app.db.enums import RequestedVia
from app.schemas.jobs import Job
from app.schemas.recordings import (
    AnalyzeRequest,
    BatchRequest,
    CleanRequest,
    RedactRequest,
    SeparateRequest,
    SoundTools,
    SplitRequest,
    TrimRequest,
)
from app.services import sound_tools, work

router = APIRouter(tags=["work"])
ACCEPTED = status.HTTP_202_ACCEPTED
UI = RequestedVia.ui


@router.post("/recordings/{recording_id}/analyze", status_code=ACCEPTED)
def analyze(db: Db, recording_id: UUID, body: AnalyzeRequest) -> Job:
    return work.analyze(db, recording_id, body, via=UI)


@router.post("/recordings/{recording_id}/clean", status_code=ACCEPTED)
def clean(db: Db, recording_id: UUID, body: CleanRequest) -> Job:
    return work.clean(db, recording_id, body, via=UI)


@router.post("/recordings/{recording_id}/separate", status_code=ACCEPTED)
def separate(db: Db, recording_id: UUID, body: SeparateRequest) -> Job:
    return work.separate(db, recording_id, body, via=UI)


@router.get("/sound-tools")
def sound_tools_now() -> SoundTools:
    """Whether noise removal and separation can be done now, and why not."""
    return sound_tools.tools()


@router.post("/recordings/{recording_id}/trim", status_code=ACCEPTED)
def trim(db: Db, recording_id: UUID, body: TrimRequest) -> Job:
    return work.trim(db, recording_id, body, via=UI)


@router.post("/recordings/{recording_id}/split", status_code=ACCEPTED)
def split(db: Db, recording_id: UUID, body: SplitRequest) -> Job:
    return work.split(db, recording_id, body, via=UI)


@router.post("/recordings/{recording_id}/redact", status_code=ACCEPTED)
def redact(db: Db, recording_id: UUID, body: RedactRequest) -> Job:
    return work.redact(db, recording_id, body, via=UI)


@router.post("/batch", status_code=ACCEPTED)
def batch(db: Db, body: BatchRequest) -> Job:
    return work.batch(db, body, via=UI)
