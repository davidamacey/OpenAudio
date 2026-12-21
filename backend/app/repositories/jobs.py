"""SQL for jobs and job outputs. Each query names the index it uses."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db.enums import JobKind, JobStatus
from app.db.models import Collection, Job, JobOutput, Recording


def by_public_id(db: Session, public_id: UUID, *, for_update: bool = False) -> Job | None:
    """uq_jobs_public_id."""
    stmt = select(Job).where(Job.public_id == public_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).one_or_none()


def lock(db: Session, job_id: int) -> Job | None:
    """Primary key, row lock: one writer per job (worker start, finish, cancel)."""
    return db.scalars(select(Job).where(Job.id == job_id).with_for_update()).one_or_none()


def children(db: Session, parent_id: int) -> list[Job]:
    """ix_jobs_parent_job_id; creation order is step order."""
    return list(db.scalars(select(Job).where(Job.parent_job_id == parent_id).order_by(Job.id)))


def children_of(db: Session, parent_ids: Sequence[int]) -> dict[int, list[Job]]:
    out: dict[int, list[Job]] = defaultdict(list)
    if not parent_ids:
        return out
    for job in db.scalars(select(Job).where(Job.parent_job_id.in_(parent_ids)).order_by(Job.id)):
        assert job.parent_job_id is not None
        out[job.parent_job_id].append(job)
    return out


def list_page(
    db: Session,
    *,
    status: JobStatus | None,
    recording_id: int | None,
    kind: JobKind | None,
    after: tuple[datetime, int] | None,
    limit: int,
) -> list[Job]:
    """ix_jobs_created_at_id; ix_jobs_status_created_at for ?status; ix_jobs_recording_created_at
    for ?recording. Only top-level jobs are listed; steps come inside their parent."""
    stmt = select(Job).where(Job.parent_job_id.is_(None))
    if status is not None:
        stmt = stmt.where(Job.status == status)
    if recording_id is not None:
        stmt = stmt.where(Job.recording_id == recording_id)
    if kind is not None:
        stmt = stmt.where(Job.kind == kind)
    if after is not None:
        created, jid = after
        stmt = stmt.where(
            or_(Job.created_at < created, and_(Job.created_at == created, Job.id < jid))
        )
    stmt = stmt.order_by(Job.created_at.desc(), Job.id.desc()).limit(limit + 1)
    return list(db.scalars(stmt))


def latest_for_recording(db: Session, recording_id: int) -> Job | None:
    """ix_jobs_recording_created_at."""
    return db.scalars(
        select(Job).where(Job.recording_id == recording_id).order_by(Job.created_at.desc()).limit(1)
    ).one_or_none()


def outputs_of(db: Session, job_ids: Sequence[int]) -> dict[int, list[JobOutput]]:
    """ix_job_outputs_job_id."""
    out: dict[int, list[JobOutput]] = defaultdict(list)
    if not job_ids:
        return out
    for row in db.scalars(
        select(JobOutput).where(JobOutput.job_id.in_(job_ids)).order_by(JobOutput.id)
    ):
        out[row.job_id].append(row)
    return out


def output_by_public_id(db: Session, public_id: UUID) -> JobOutput | None:
    """uq_job_outputs_public_id."""
    return db.scalars(select(JobOutput).where(JobOutput.public_id == public_id)).one_or_none()


def public_ids(
    db: Session,
    *,
    recording_ids: Sequence[int],
    collection_ids: Sequence[int],
    job_ids: Sequence[int],
) -> tuple[dict[int, UUID], dict[int, UUID], dict[int, UUID]]:
    """Public ids for the foreign keys of a page of jobs, three set queries."""

    def fetch(
        model: type[Recording] | type[Collection] | type[Job], ids: Sequence[int]
    ) -> dict[int, UUID]:
        if not ids:
            return {}
        rows = db.execute(select(model.id, model.public_id).where(model.id.in_(set(ids))))
        return dict(rows.all())

    return (
        fetch(Recording, recording_ids),
        fetch(Collection, collection_ids),
        fetch(Job, job_ids),
    )


def stale(db: Session, *, queued_before: datetime, running_before: datetime) -> list[Job]:
    """ix_jobs_status_created_at: enqueued jobs never picked up, and running jobs past the time
    limit (their worker died without a redelivery)."""
    return list(
        db.scalars(
            select(Job)
            .where(
                or_(
                    and_(
                        Job.status == JobStatus.queued,
                        Job.celery_id.is_not(None),
                        Job.updated_at < queued_before,
                    ),
                    and_(
                        Job.status.in_([JobStatus.running, JobStatus.cancelling]),
                        Job.started_at < running_before,
                        # Parents run as long as their children; only tasks have a time limit.
                        Job.kind.not_in([JobKind.analyze, JobKind.batch, JobKind.pipeline]),
                    ),
                )
            )
            .with_for_update(skip_locked=True)
        )
    )


def ids_for_recordings(db: Session, recording_ids: Sequence[int]) -> list[int]:
    """ix_jobs_recording_created_at (leading recording_id)."""
    if not recording_ids:
        return []
    return list(db.scalars(select(Job.id).where(Job.recording_id.in_(recording_ids))))


def latest_results(
    db: Session, collection_ids: Sequence[int], kind: JobKind, status: JobStatus
) -> dict[int, dict[str, Any]]:
    """ix_jobs_collection_id; the newest matching job per collection (DISTINCT ON), one query."""
    if not collection_ids:
        return {}
    rows = db.execute(
        select(Job.collection_id, Job.result)
        .where(Job.collection_id.in_(collection_ids), Job.kind == kind, Job.status == status)
        .order_by(Job.collection_id, Job.created_at.desc())
        .distinct(Job.collection_id)
    )
    return {int(cid): dict(result) for cid, result in rows if cid is not None}


def descendant_ids(db: Session, job_id: int) -> list[int]:
    """The job and every job below it (recursive over ix_jobs_parent_job_id)."""
    tree = select(Job.id).where(Job.id == job_id).cte("tree", recursive=True)
    tree = tree.union_all(select(Job.id).where(Job.parent_job_id == tree.c.id))
    return list(db.scalars(select(tree.c.id)))
