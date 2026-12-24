"""SQL for jobs and job outputs. Each query names the index it uses."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, insert, literal, not_, or_, select, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.db.enums import TERMINAL_STATUSES, JobKind, JobStatus, RecordingStatus
from app.db.models import Collection, Job, JobOutput, Recording
from app.repositories.paging import cursor_row

INGEST_KINDS = (JobKind.ingest, JobKind.url_import)


def by_public_id(db: Session, public_id: UUID) -> Job | None:
    """uq_jobs_public_id. To change the job, lock it with its parents (`flow.lock_lineage`)."""
    return db.scalars(select(Job).where(Job.public_id == public_id)).one_or_none()


def lock(db: Session, job_id: int, *, skip_locked: bool = False) -> Job | None:
    """Primary key, row lock: one writer per job (worker start, finish, cancel). The locked row
    replaces what the session held (populate_existing), so a decision is never made on a stale read.
    Lock a job's parents first (`lineage_ids`): one lock order, parent before child."""
    stmt = select(Job).where(Job.id == job_id).with_for_update(skip_locked=skip_locked)
    return db.scalars(stmt.execution_options(populate_existing=True)).one_or_none()


def lineage_ids(db: Session, job_id: int) -> list[int]:
    """The job's ancestors and the job, root first (recursive over the primary key)."""
    up = (
        select(Job.id, Job.parent_job_id, literal(0).label("depth"))
        .where(Job.id == job_id)
        .cte("up", recursive=True)
    )
    up = up.union_all(
        select(Job.id, Job.parent_job_id, up.c.depth + 1).where(Job.id == up.c.parent_job_id)
    )
    return list(db.scalars(select(up.c.id).order_by(up.c.depth.desc())))


def lock_subtree(db: Session, job_id: int) -> list[Job]:
    """Every job below this one, locked in id order, which is creation order, so a parent is
    locked before its children (recursive over ix_jobs_parent_job_id_id). Lock the job itself
    first."""
    tree = select(Job.id).where(Job.parent_job_id == job_id).cte("below", recursive=True)
    tree = tree.union_all(select(Job.id).where(Job.parent_job_id == tree.c.id))
    stmt = (
        select(Job)
        .where(Job.id.in_(select(tree.c.id)))
        .order_by(Job.id)
        .with_for_update(of=Job)
        .execution_options(populate_existing=True)
    )
    return list(db.scalars(stmt))


def set_status(
    db: Session, ids: Sequence[int], status: JobStatus, *, finished_at: datetime | None
) -> None:
    """One UPDATE for many jobs (cancel); the session's copies are updated too."""
    if not ids:
        return
    values: dict[str, Any] = {"status": status}
    if finished_at is not None:
        values["finished_at"] = finished_at
    db.execute(update(Job).where(Job.id.in_(ids)).values(**values))


def insert_many(db: Session, rows: list[dict[str, Any]]) -> list[Job]:
    """One bulk INSERT ... RETURNING for many jobs, returned in the order of `rows`."""
    if not rows:
        return []
    stmt = insert(Job).returning(Job, sort_by_parameter_order=True)
    return list(db.scalars(stmt, rows))


def children(db: Session, parent_id: int) -> list[Job]:
    """ix_jobs_parent_job_id_id; creation order is step order."""
    return list(db.scalars(select(Job).where(Job.parent_job_id == parent_id).order_by(Job.id)))


@dataclass(frozen=True)
class ChildCounts:
    """Where a parent's children stand, without reading their rows."""

    total: int
    succeeded: int
    ended: int
    # Sent or running and not ended: what counts against a batch's wave.
    active: int
    progress: float


def child_counts(db: Session, parent_id: int) -> ChildCounts:
    """ix_jobs_parent_job_id_id; one aggregate row (COUNT ... FILTER), however many children."""
    ended = Job.status.in_(TERMINAL_STATUSES)
    started = or_(Job.status != JobStatus.queued, Job.celery_id.is_not(None))
    total, succeeded, done, active, progress = db.execute(
        select(
            func.count(),
            func.count().filter(Job.status == JobStatus.succeeded),
            func.count().filter(ended),
            func.count().filter(and_(started, not_(ended))),
            func.coalesce(func.sum(Job.progress), 0.0),
        ).where(Job.parent_job_id == parent_id)
    ).one()
    return ChildCounts(int(total), int(succeeded), int(done), int(active), float(progress))


def unstarted_children(db: Session, parent_id: int, limit: int) -> list[Job]:
    """ix_jobs_parent_job_id_id: the first `limit` children not yet sent (queued, no task id), in
    creation order."""
    return list(
        db.scalars(
            select(Job)
            .where(
                Job.parent_job_id == parent_id,
                Job.status == JobStatus.queued,
                Job.celery_id.is_(None),
            )
            .order_by(Job.id)
            .limit(limit)
        )
    )


def first_unsuccessful_child(db: Session, parent_id: int) -> tuple[JobStatus, str | None] | None:
    """ix_jobs_parent_job_id_id: the status and error of the first child that ended without
    success."""
    row = db.execute(
        select(Job.status, Job.error)
        .where(
            Job.parent_job_id == parent_id,
            Job.status.in_(TERMINAL_STATUSES),
            Job.status != JobStatus.succeeded,
        )
        .order_by(Job.id)
        .limit(1)
    ).one_or_none()
    return None if row is None else (row[0], row[1])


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
    after: UUID | None,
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
        created, jid = cursor_row(db, Job, after, Job.created_at, Job.id)
        stmt = stmt.where(
            or_(Job.created_at < created, and_(Job.created_at == created, Job.id < jid))
        )
    stmt = stmt.order_by(Job.created_at.desc(), Job.id.desc()).limit(limit + 1)
    return list(db.scalars(stmt))


_ONE_BATCH = 0x6F616261  # "oaba"


def the_open_batch(db: Session, recordings: str) -> Job | None:
    """ix_jobs_status_created_at: the batch over this choice of recordings (`BatchParams.recordings`) that has
    not ended. Until this transaction ends nobody else gets an answer (an advisory lock, for there is no row
    to lock when there is none), so the caller may start one when there is none."""
    db.execute(select(func.pg_advisory_xact_lock(_ONE_BATCH)))
    return db.scalars(
        select(Job)
        .where(
            Job.status.in_([s for s in JobStatus if s not in TERMINAL_STATUSES]),
            Job.kind == JobKind.batch,
            Job.params["recordings"].astext == recordings,
        )
        .order_by(Job.status, Job.created_at)
        .limit(1)
    ).first()


def recent_params(db: Session, kind: JobKind, *, among: int = 200) -> list[dict[str, Any]]:
    """The params of the jobs of this kind among the `among` newest jobs, steps included;
    ix_jobs_created_at_id."""
    newest = (
        select(Job.kind, Job.params)
        .order_by(Job.created_at.desc(), Job.id.desc())
        .limit(among)
        .subquery()
    )
    return list(db.scalars(select(newest.c.params).where(newest.c.kind == kind)))


def ingest_job_of(db: Session, recording_id: int) -> Job | None:
    """The recording's newest ingest or URL import job; ix_jobs_recording_created_at."""
    return db.scalars(
        select(Job)
        .where(Job.recording_id == recording_id, Job.kind.in_(INGEST_KINDS))
        .order_by(Job.created_at.desc())
        .limit(1)
    ).one_or_none()


def fail_ingesting_recordings(db: Session, recording_ids: Sequence[int], error: str) -> None:
    """Ingests that ended without success fail their recordings, those still ingesting (a
    re-upload then ingests them again). Primary key, one statement."""
    if not recording_ids:
        return
    db.execute(
        update(Recording)
        .where(Recording.id.in_(recording_ids), Recording.status == RecordingStatus.ingesting)
        .values(status=RecordingStatus.failed, error=error[:4000])
    )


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


def stale_ids(
    db: Session,
    *,
    queued_before: datetime,
    running_before: datetime,
    queued_kinds: Sequence[JobKind],
    untimed: Sequence[JobKind],
    limit: int,
) -> list[int]:
    """ix_jobs_status_created_at: sent jobs of `queued_kinds` (those whose queue is idle) never
    picked up (a job not yet sent has no celery_id, so a batch's waiting jobs are never here), and
    running jobs past the time limit (their worker died without a redelivery; `untimed` kinds, the
    parents, run as long as their children). No lock: the reaper locks each one after its parents.
    Sorted here, not in SQL: ORDER BY id with a LIMIT makes the planner walk the primary key
    through every job instead of using the index."""
    return sorted(
        db.scalars(
            select(Job.id)
            .where(
                or_(
                    and_(
                        Job.status == JobStatus.queued,
                        Job.celery_id.is_not(None),
                        Job.updated_at < queued_before,
                        Job.kind.in_(queued_kinds),
                    ),
                    and_(
                        Job.status.in_([JobStatus.running, JobStatus.cancelling]),
                        Job.started_at < running_before,
                        Job.kind.not_in(untimed),
                    ),
                )
            )
            .limit(limit)
        )
    )


def running_tasks(db: Session, kinds: Iterable[JobKind], *, limit: int) -> dict[int, str]:
    """ix_jobs_status_created_at: the running jobs of these kinds and the task each runs under. No lock:
    `flow.resend_lost` locks each one after its parents."""
    rows = db.execute(
        select(Job.id, Job.celery_id)
        .where(
            Job.status == JobStatus.running,
            Job.kind.in_(sorted(kinds)),
            Job.celery_id.is_not(None),
        )
        .limit(limit)
    )
    return {job_id: task_id for job_id, task_id in rows if task_id is not None}


def open_ids_for_recordings(db: Session, recording_ids: Sequence[int]) -> list[int]:
    """Jobs of these recordings that have not ended, the topmost of each tree among them (a step
    whose chain is also listed is left out: ending the chain ends it). ix_jobs_recording_created_at
    (leading recording_id). No lock: `flow.end_before_delete` locks each after its parents."""
    if not recording_ids:
        return []
    rows = db.execute(
        select(Job.id, Job.parent_job_id).where(
            Job.recording_id.in_(recording_ids), Job.status.not_in(TERMINAL_STATUSES)
        )
    ).all()
    ids = {job_id for job_id, _ in rows}
    return sorted(job_id for job_id, parent in rows if parent not in ids)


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
        .ext(distinct_on(Job.collection_id))
    )
    return {int(cid): dict(result) for cid, result in rows if cid is not None}


def descendant_ids(db: Session, job_id: int) -> list[int]:
    """The job and every job below it (recursive over ix_jobs_parent_job_id_id)."""
    tree = select(Job.id).where(Job.id == job_id).cte("tree", recursive=True)
    tree = tree.union_all(select(Job.id).where(Job.parent_job_id == tree.c.id))
    return list(db.scalars(select(tree.c.id)))
