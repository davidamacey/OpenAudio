"""Job lifecycle: create, enqueue after commit, finish with propagation to parents, cancel, retry.

Ordering lives in the database, not in Celery chains: a parent `analyze` job owns one child per
step and the next child is enqueued only when the previous one succeeds; a failed or cancelled step
marks the rest `skipped` and fails the parent (BE M2, M3). A `batch` parent runs its children side
by side and finishes when all of them have. Tasks are sent from an `after_commit` hook, so a worker
never sees a job whose row is not committed, and a rolled-back request sends nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.db.enums import TERMINAL_STATUSES, JobKind, JobStatus, RequestedVia
from app.db.models import Job
from app.jobs import params as job_params
from app.repositories import jobs as jobs_repo

log = logging.getLogger(__name__)

_PENDING = "openaudio_enqueue"
Sender = Callable[[str, str, int, str], None]


def _celery_send(name: str, queue: str, job_id: int, task_id: str) -> None:
    from app.core.celery import celery_app

    celery_app.send_task(name, kwargs={"job_id": job_id}, queue=queue, task_id=task_id)


_sender: list[Sender] = [_celery_send]


def set_sender(sender: Sender) -> Sender:
    """Swap how tasks are sent (tests record them instead); returns the previous sender."""
    previous = _sender[0]
    _sender[0] = sender
    return previous


def now() -> datetime:
    return datetime.now(UTC)


@event.listens_for(Session, "after_commit")
def _send_pending(session: Session) -> None:
    pending: list[tuple[str, str, int, str]] = session.info.pop(_PENDING, [])
    for name, queue, job_id, task_id in pending:
        try:
            _sender[0](name, queue, job_id, task_id)
        except Exception:
            # The row stays queued with celery_id set; the reaper fails it with a clear message.
            log.exception("could not send job %s to the broker", job_id)


@event.listens_for(Session, "after_rollback")
def _drop_pending(session: Session) -> None:
    session.info.pop(_PENDING, None)


def create(
    db: Session,
    kind: JobKind,
    params: BaseModel | dict[str, Any],
    *,
    via: RequestedVia,
    recording_id: int | None = None,
    collection_id: int | None = None,
    parent: Job | None = None,
) -> Job:
    job = Job(
        kind=kind,
        status=JobStatus.queued,
        params=job_params.validate(kind, params),
        result={},
        recording_id=recording_id,
        collection_id=collection_id,
        parent_job_id=parent.id if parent is not None else None,
        requested_via=via,
        progress=0.0,
        deliveries=0,
    )
    db.add(job)
    db.flush()
    return job


def enqueue(db: Session, job: Job) -> None:
    """Send the job's task once the transaction commits."""
    from app.core.celery import queue_for, task_name

    if job.kind in job_params.PARENT_KINDS:
        raise ValueError(f"{job.kind} jobs have no task; enqueue their children")
    job.celery_id = str(job.public_id)
    db.info.setdefault(_PENDING, []).append(
        (task_name(job.kind), queue_for(job.kind), job.id, job.celery_id)
    )


def start_children(db: Session, parent: Job) -> None:
    """Sequential parents start their first child; batches start every child."""
    if parent.status == JobStatus.queued:
        parent.status = JobStatus.running
        parent.started_at = now()
    kids = jobs_repo.children(db, parent.id)
    if parent.kind in job_params.SEQUENTIAL_KINDS:
        kids = kids[:1]
    for kid in kids:
        _start(db, kid, parent.recording_id)


def _start(db: Session, job: Job, recording_id: int | None = None) -> None:
    """Enqueue a job, or start a parent's children; a job created before its recording existed
    (a step after a URL import) takes the recording found by the step before it."""
    if job.recording_id is None and recording_id is not None:
        job.recording_id = recording_id
        for kid in jobs_repo.children(db, job.id):
            if kid.recording_id is None:
                kid.recording_id = recording_id
    if job.kind in job_params.PARENT_KINDS:
        start_children(db, job)
    else:
        enqueue(db, job)


def finish(
    db: Session,
    job: Job,
    status: JobStatus,
    *,
    error: str | None = None,
    summary: str | None = None,
    result: dict[str, Any] | None = None,
) -> None:
    job.status = status
    job.finished_at = now()
    if status == JobStatus.succeeded:
        job.progress = 1.0
    if error is not None:
        job.error = error[:4000]
    if summary is not None:
        job.summary = summary
    if result is not None:
        job.result = result
    db.flush()
    if job.parent_job_id is not None:
        parent = jobs_repo.lock(db, job.parent_job_id)
        if parent is not None:
            on_child_finished(db, parent)


def on_child_finished(db: Session, parent: Job) -> None:
    if parent.status in TERMINAL_STATUSES:
        return
    kids = jobs_repo.children(db, parent.id)
    parent.progress = sum(k.progress for k in kids) / max(1, len(kids))
    if parent.kind in job_params.SEQUENTIAL_KINDS:
        _advance_sequence(db, parent, kids)
    else:
        _advance_batch(db, parent, kids)


def _advance_sequence(db: Session, parent: Job, kids: list[Job]) -> None:
    broken = next((k for k in kids if k.status in (JobStatus.failed, JobStatus.cancelled)), None)
    if broken is not None:
        for kid in kids:
            if kid.status == JobStatus.queued:
                kid.status = JobStatus.skipped
                kid.finished_at = now()
        status = JobStatus.cancelled if broken.status == JobStatus.cancelled else JobStatus.failed
        finish(
            db,
            parent,
            status,
            error=f"{broken.kind.value} {broken.status.value}: {broken.error or 'no detail'}",
            summary=_join_summaries(kids),
        )
        return
    waiting = [k for k in kids if k.status == JobStatus.queued]
    if any(k.status in (JobStatus.running, JobStatus.cancelling) for k in kids):
        return
    done = [k for k in kids if k.status == JobStatus.succeeded]
    found = next((k.recording_id for k in reversed(done) if k.recording_id), None)
    if parent.recording_id is None and found is not None:
        parent.recording_id = found
    if waiting:
        if waiting[0].celery_id is None:
            _start(db, waiting[0], found or parent.recording_id)
        return
    finish(db, parent, JobStatus.succeeded, summary=_join_summaries(kids))


def _advance_batch(db: Session, parent: Job, kids: list[Job]) -> None:
    if not all(k.status in TERMINAL_STATUSES for k in kids):
        return
    ok = sum(1 for k in kids if k.status == JobStatus.succeeded)
    summary = f"{ok} of {len(kids)} recordings done."
    if ok == len(kids):
        finish(db, parent, JobStatus.succeeded, summary=summary)
    else:
        failed = [k for k in kids if k.status != JobStatus.succeeded]
        finish(
            db,
            parent,
            JobStatus.failed,
            summary=summary,
            error=f"{len(failed)} failed or were cancelled; first: {failed[0].error or failed[0].status.value}",
        )


def _join_summaries(kids: list[Job]) -> str:
    return " ".join(k.summary for k in kids if k.summary)


def cancel(db: Session, job: Job) -> None:
    """Queued jobs stop at once; running ones are asked to stop between chunks (cooperative)."""
    if job.status in TERMINAL_STATUSES:
        raise Conflict(f"the job is already {job.status.value}")
    if job.kind in job_params.PARENT_KINDS:
        for kid in jobs_repo.children(db, job.id):
            locked = jobs_repo.lock(db, kid.id)
            if locked is not None and locked.status not in TERMINAL_STATUSES:
                _cancel_one(locked)
        finish(db, job, JobStatus.cancelled)
        return
    if job.status == JobStatus.queued:
        _revoke(job)
        finish(db, job, JobStatus.cancelled)
    else:
        job.status = JobStatus.cancelling
        db.flush()


def _cancel_one(job: Job) -> None:
    if job.kind in job_params.PARENT_KINDS or job.status == JobStatus.queued:
        _revoke(job)
        job.status = JobStatus.cancelled
        job.finished_at = now()
    else:
        job.status = JobStatus.cancelling


def _revoke(job: Job) -> None:
    if job.celery_id is None:
        return
    from kombu.exceptions import OperationalError

    from app.core.celery import celery_app

    try:
        celery_app.control.revoke(job.celery_id)
    except (OperationalError, OSError):
        # The worker also checks the row before running, so a lost revoke is harmless.
        log.warning("revoke of job %s failed; the worker will skip it", job.public_id)


def reap_stale(db: Session, *, queued_for: timedelta, running_for: timedelta) -> int:
    stale = jobs_repo.stale(
        db, queued_before=now() - queued_for, running_before=now() - running_for
    )
    for job in stale:
        if job.status == JobStatus.queued:
            finish(
                db, job, JobStatus.failed, error="no worker picked the job up; check the workers"
            )
        else:
            finish(db, job, JobStatus.failed, error="the worker stopped without reporting back")
    return len(stale)
