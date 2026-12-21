"""Jobs: list, read, cancel, retry."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import JobKind, JobStatus
from app.schemas.common import Page
from app.schemas.jobs import Job


def list_jobs(
    db: Session,
    *,
    status: JobStatus | None,
    recording: UUID | None,
    kind: JobKind | None,
    cursor: str | None,
    limit: int,
) -> Page[Job]:
    raise NotImplementedError


def get_job(db: Session, job_id: UUID) -> Job:
    raise NotImplementedError


def cancel_job(db: Session, job_id: UUID) -> Job:
    raise NotImplementedError


def retry_job(db: Session, job_id: UUID) -> Job:
    raise NotImplementedError
