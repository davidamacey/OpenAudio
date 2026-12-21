"""Work requests on recordings: each validates and queues one job (or a chain or batch)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import RequestedVia
from app.schemas.jobs import Job
from app.schemas.recordings import (
    AnalyzeRequest,
    BatchRequest,
    CleanRequest,
    RedactRequest,
    SeparateRequest,
    SplitRequest,
    TrimRequest,
)


def analyze(db: Session, recording_id: UUID, body: AnalyzeRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def clean(db: Session, recording_id: UUID, body: CleanRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def separate(db: Session, recording_id: UUID, body: SeparateRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def trim(db: Session, recording_id: UUID, body: TrimRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def split(db: Session, recording_id: UUID, body: SplitRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def redact(db: Session, recording_id: UUID, body: RedactRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def batch(db: Session, body: BatchRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError
