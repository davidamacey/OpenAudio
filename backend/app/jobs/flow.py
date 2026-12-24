"""Job lifecycle: create, enqueue after commit, finish with propagation to parents, cancel, retry.

Ordering lives in the database, not in Celery chains: a parent `analyze` job owns one child per
step and the next child is enqueued only when the previous one succeeds; a failed or cancelled step
marks the rest `skipped` and fails the parent (BE M2, M3). A `batch` parent runs its children side
by side, at most BATCH_WAVE_SIZE at a time, and finishes when all of them have. Tasks are sent (and
revoked) from an `after_commit` hook, so a worker never sees a job whose row is not committed, and a
rolled-back request sends nothing.

Lock order: a job's parents are locked before the job (`lock_lineage`), and a job before the jobs
below it (`jobs_repo.lock_subtree`), on every path, so two transactions on one tree wait for each
other instead of deadlocking (PostgreSQL manual, "Deadlocks": take locks in a consistent order).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from pydantic import BaseModel
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict
from app.db.enums import TERMINAL_STATUSES, JobKind, JobStatus, RequestedVia
from app.db.models import Job
from app.jobs import params as job_params
from app.repositories import jobs as jobs_repo

log = logging.getLogger(__name__)

_PENDING = "openaudio_enqueue"
_REVOKE = "openaudio_revoke"
_ENGINE = "openaudio_cancel_in_engine"
# The one task a parent has: a batch's children are created by a worker, not in the request.
FAN_OUT_TASK = "openaudio.fan_out_batch"
FAN_OUT_QUEUE = "cpu"
REAP_LIMIT = 500
# task name, queue, job id, Celery task id, seconds to wait before it runs
Sender = Callable[[str, str, int, str, float], None]


def _celery_send(name: str, queue: str, job_id: int, task_id: str, delay_s: float) -> None:
    from app.core.celery import celery_app

    celery_app.send_task(
        name, kwargs={"job_id": job_id}, queue=queue, task_id=task_id, countdown=delay_s or None
    )


def _celery_revoke(task_ids: list[str]) -> None:
    from app.core.celery import celery_app

    # revoke takes a list of ids (Celery user guide, Workers: Revoking multiple tasks).
    celery_app.control.revoke(task_ids)


def _celery_cancel_in_engine(public_ids: list[str]) -> None:
    from app.core.celery import CANCEL_ENGINE_TASK, celery_app

    celery_app.send_task(CANCEL_ENGINE_TASK, kwargs={"job_ids": public_ids})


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
    pending: list[tuple[str, str, int, str, float]] = session.info.pop(_PENDING, [])
    for name, queue, job_id, task_id, delay_s in pending:
        try:
            _sender[0](name, queue, job_id, task_id, delay_s)
        except Exception:
            # The row stays queued with celery_id set; the reaper fails it with a clear message.
            log.exception("could not send job %s to the broker", job_id)
    revoked: list[str] = session.info.pop(_REVOKE, [])
    if revoked:
        from kombu.exceptions import OperationalError

        try:
            _celery_revoke(revoked)
        except (OperationalError, OSError):
            # The worker also checks the row before running, so a lost revoke is harmless.
            log.warning(
                "revoke of %d cancelled jobs failed; the worker will skip them", len(revoked)
            )
    in_engine: list[str] = session.info.pop(_ENGINE, [])
    if in_engine:
        try:
            _celery_cancel_in_engine(in_engine)
        except Exception:
            # What is committed stays: the engine ends these at their own deadline.
            log.exception("could not cancel in the engine: %s", ", ".join(in_engine))


@event.listens_for(Session, "after_rollback")
def _drop_pending(session: Session) -> None:
    session.info.pop(_PENDING, None)
    session.info.pop(_REVOKE, None)
    session.info.pop(_ENGINE, None)


def new_row(
    kind: JobKind,
    params: BaseModel | dict[str, Any],
    *,
    via: RequestedVia,
    recording_id: int | None = None,
    collection_id: int | None = None,
    parent_id: int | None = None,
    skipped: str | None = None,
) -> dict[str, Any]:
    """The column values of a new queued job, its params validated for its kind. `skipped`: why it will
    never run; it is then ended from the start."""
    return {
        "kind": kind,
        "status": JobStatus.skipped if skipped else JobStatus.queued,
        "error": skipped,
        "summary": skipped,
        "finished_at": now() if skipped else None,
        "params": job_params.validate(kind, params),
        "result": {},
        "recording_id": recording_id,
        "collection_id": collection_id,
        "parent_job_id": parent_id,
        "requested_via": via,
        "progress": 0.0,
        "deliveries": 0,
    }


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
        **new_row(
            kind,
            params,
            via=via,
            recording_id=recording_id,
            collection_id=collection_id,
            parent_id=parent.id if parent is not None else None,
        )
    )
    db.add(job)
    db.flush()
    return job


def create_many(db: Session, rows: list[dict[str, Any]]) -> list[Job]:
    """Many jobs from `new_row` values in one bulk insert, in the order given."""
    return jobs_repo.insert_many(db, rows)


def enqueue(db: Session, job: Job, *, delay_s: float = 0.0) -> None:
    """Send the job's task once the transaction commits, to run after `delay_s`."""
    from app.core.celery import queue_for, task_name

    if job.kind in job_params.PARENT_KINDS:
        raise ValueError(f"{job.kind} jobs have no task; enqueue their children")
    _send_after_commit(db, job, task_name(job.kind), queue_for(job.kind), delay_s=delay_s)


def wait_and_retry(db: Session, job: Job, delay_s: float) -> None:
    """Put a running job back in its queue, to run again after `delay_s`. For its parent it is a
    queued step like any other: nothing after it starts, and a cancel ends it."""
    job.status = JobStatus.queued
    job.started_at = None
    enqueue(db, job, delay_s=delay_s)


def enqueue_fan_out(db: Session, batch: Job) -> None:
    """Send the task that creates a batch's children; the reaper fails the batch if it is lost."""
    if batch.kind != JobKind.batch:
        raise ValueError(f"only a batch fans out, not {batch.kind}")
    _send_after_commit(db, batch, FAN_OUT_TASK, FAN_OUT_QUEUE)


def _send_after_commit(
    db: Session, job: Job, name: str, queue: str, *, delay_s: float = 0.0
) -> None:
    # Sent before: a new id. A worker drops a task whose id was revoked, and a message still in the
    # broker under the old one is another task.
    job.celery_id = str(job.public_id if job.celery_id is None else uuid4())
    db.info.setdefault(_PENDING, []).append((name, queue, job.id, job.celery_id, delay_s))


def lock_lineage(db: Session, job_id: int, *, skip_locked: bool = False) -> Job | None:
    """Lock the job's parents, root first, then the job (None when it is gone, or locked by
    someone else with `skip_locked`). Every path that changes a job and then its parent starts here."""
    job: Job | None = None
    ids = jobs_repo.lineage_ids(db, job_id)
    for i, row_id in enumerate(ids):
        job = jobs_repo.lock(db, row_id, skip_locked=skip_locked and i == len(ids) - 1)
    return job


def start_children(db: Session, parent: Job, kids: Sequence[Job] | None = None) -> None:
    """Sequential parents start their first child; a batch starts its first wave."""
    if parent.status == JobStatus.queued:
        parent.status = JobStatus.running
        parent.started_at = now()
    if parent.kind in job_params.SEQUENTIAL_KINDS:
        kids = jobs_repo.children(db, parent.id) if kids is None else list(kids)
        _start_all(db, kids[:1], parent.recording_id)
    else:
        _start_wave(db, parent)


def _start_wave(db: Session, parent: Job, counts: jobs_repo.ChildCounts | None = None) -> None:
    """Top a batch up to BATCH_WAVE_SIZE jobs or chains queued or running. Counted in SQL, so a
    batch of thousands reads only the few children it starts."""
    if counts is None:
        db.flush()  # the counts must see what this transaction has started or ended
        counts = jobs_repo.child_counts(db, parent.id)
    room = get_settings().batch_wave_size - counts.active
    if room > 0:
        _start_all(db, jobs_repo.unstarted_children(db, parent.id, room), None)
        db.flush()  # a later count in this transaction sees these as started


def _start_all(db: Session, jobs: Sequence[Job], recording_id: int | None) -> None:
    """Enqueue jobs, or start parents' children (read once for all of them); a job created before
    its recording existed (a step after a URL import) takes the recording found by the step before."""
    nested = [j.id for j in jobs if j.kind in job_params.PARENT_KINDS]
    below = jobs_repo.children_of(db, nested) if nested else {}
    for job in jobs:
        kids = below.get(job.id, [])
        if job.recording_id is None and recording_id is not None:
            job.recording_id = recording_id
            for kid in kids:
                if kid.recording_id is None:
                    kid.recording_id = recording_id
        if job.kind in job_params.PARENT_KINDS:
            start_children(db, job, kids)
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
    fail_ingest: bool = True,
) -> None:
    """End a job and tell its parent. The caller holds the job's lineage (`lock_lineage`). An
    ingest that ends without success fails its recording, unless `fail_ingest` is False (the
    recording is being deleted)."""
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
    if status != JobStatus.succeeded:
        _cancel_in_engine_after_commit(db, [job])
        if fail_ingest:
            _fail_ingests(db, [job], status, job.error)
    if job.parent_job_id is not None:
        parent = jobs_repo.lock(db, job.parent_job_id)
        if parent is not None:
            on_child_finished(db, parent)


def _fail_ingests(
    db: Session, jobs: Sequence[Job], status: JobStatus, error: str | None = None
) -> None:
    """Ingest and URL import jobs that ended without success fail their recordings: every path
    that ends a job (finish, a bulk cancel, a skip) comes here, so none is left `ingesting`."""
    ids = [j.recording_id for j in jobs if j.kind in jobs_repo.INGEST_KINDS and j.recording_id]
    if ids:
        jobs_repo.fail_ingesting_recordings(db, ids, error or f"the ingest was {status.value}")


def on_child_finished(db: Session, parent: Job) -> None:
    # A parent being cancelled is finished by `cancel` itself; it starts nothing new meanwhile.
    if parent.status in TERMINAL_STATUSES or parent.status == JobStatus.cancelling:
        return
    if parent.kind in job_params.SEQUENTIAL_KINDS:
        kids = jobs_repo.children(db, parent.id)
        parent.progress = sum(k.progress for k in kids) / max(1, len(kids))
        _advance_sequence(db, parent, kids)
    else:
        _advance_batch(db, parent)


def _advance_sequence(db: Session, parent: Job, kids: list[Job]) -> None:
    # No step needs what the audio engine finds, so its failure stops nothing and is told at the end.
    broken = next(
        (
            k
            for k in kids
            if k.status == JobStatus.cancelled
            or (k.status == JobStatus.failed and k.kind not in job_params.ENGINE_JOB_KINDS)
        ),
        None,
    )
    if broken is not None:
        skipped = [kid for kid in kids if kid.status == JobStatus.queued]
        for kid in skipped:
            kid.status = JobStatus.skipped
            kid.finished_at = now()
        _fail_ingests(db, skipped, JobStatus.skipped)
        status = JobStatus.cancelled if broken.status == JobStatus.cancelled else JobStatus.failed
        finish(db, parent, status, error=_how_it_ended(broken), summary=_join_summaries(kids))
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
            _start_all(db, waiting[:1], found or parent.recording_id)
        return
    status, error = JobStatus.succeeded, None
    if lost := next((k for k in kids if k.status == JobStatus.failed), None):
        status, error = JobStatus.failed, _how_it_ended(lost)
    elif not done or (parent.kind == JobKind.pipeline and kids[-1].status == JobStatus.skipped):
        # Without any result, or without the one a tool asked for, the parent did nothing either.
        status, error = JobStatus.skipped, kids[-1].error
    finish(db, parent, status, error=error, summary=_join_summaries(kids))


def _how_it_ended(kid: Job) -> str:
    return f"{kid.kind.value} {kid.status.value}: {kid.error or 'no detail'}"


def _advance_batch(db: Session, parent: Job) -> None:
    db.flush()  # the counts must see the child that just ended
    counts = jobs_repo.child_counts(db, parent.id)
    parent.progress = counts.progress / max(1, counts.total)
    if counts.ended < counts.total:
        _start_wave(db, parent, counts)
        return
    summary = f"{counts.succeeded} of {counts.total} recordings done."
    if counts.succeeded == counts.total:
        finish(db, parent, JobStatus.succeeded, summary=summary)
        return
    first = jobs_repo.first_unsuccessful_child(db, parent.id)
    detail = (first[1] or first[0].value) if first else "unknown"
    finish(
        db,
        parent,
        JobStatus.failed,
        summary=summary,
        error=f"{counts.total - counts.succeeded} failed or were cancelled; first: {detail}",
    )


def _join_summaries(kids: list[Job]) -> str:
    return " ".join(k.summary for k in kids if k.summary)


def cancel(db: Session, job: Job) -> None:
    """Stop the job and everything below it. The caller holds the job's lineage (`lock_lineage`).

    Queued jobs end `cancelled` at once (a sent one is revoked after commit); running ones are
    asked to stop between chunks (`cancelling`, cooperative); parents below end `cancelled` in the
    same statement. The job itself ends through `finish`, so its own parent goes on (a batch starts
    its next chain, a chain skips its remaining steps)."""
    if job.status in TERMINAL_STATUSES:
        raise Conflict(f"the job is already {job.status.value}")
    if job.kind not in job_params.PARENT_KINDS:
        if job.status == JobStatus.queued:
            _revoke_after_commit(db, [job])
            finish(db, job, JobStatus.cancelled)
        else:
            job.status = JobStatus.cancelling
            db.flush()
        return
    job.status = JobStatus.cancelling
    db.flush()
    _stop_below(db, job, ask_running=True)
    finish(db, job, JobStatus.cancelled)


def end_before_delete(db: Session, job_ids: Sequence[int]) -> None:
    """End jobs whose recording is about to be deleted (their rows go with it, by cascade) and
    everything below them, all `cancelled`, through `finish`: a parent that is not deleted (a batch
    over many recordings) goes on to its next chain or finishes, instead of waiting for children
    that no longer exist. A running step's worker finds its row gone at its next progress report
    and stops.

    Every job is locked first (each after its parents, in id order, then the jobs below it), and
    only then is any ended: ending one changes rows a worker on the next one also changes, so a
    lock taken after that would wait on the worker while the worker waits on this transaction.
    Their ingests do not fail their recordings (an UPDATE of a row about to be deleted, and a
    recording locked before a job). The caller locks the recordings after this, so jobs are always
    locked before recordings."""
    held: list[tuple[Job, list[Job]]] = []
    for job_id in sorted(job_ids):
        job = lock_lineage(db, job_id)
        if job is None or job.status in TERMINAL_STATUSES:
            continue
        below = jobs_repo.lock_subtree(db, job.id) if job.kind in job_params.PARENT_KINDS else []
        held.append((job, below))
    for job, below in held:
        if job.status in TERMINAL_STATUSES:
            continue  # ended meanwhile by its parent's advance
        if job.kind in job_params.PARENT_KINDS:
            _stop(db, below, ask_running=False, fail_ingest=False)
        else:
            _revoke_after_commit(db, [job])
        finish(db, job, JobStatus.cancelled, error="the recording was deleted", fail_ingest=False)


def _stop_below(db: Session, job: Job, *, ask_running: bool) -> None:
    """Lock every job below a parent and stop the open ones (`_stop`)."""
    _stop(db, jobs_repo.lock_subtree(db, job.id), ask_running=ask_running, fail_ingest=True)


def _stop(db: Session, locked: Sequence[Job], *, ask_running: bool, fail_ingest: bool) -> None:
    """Of jobs below a parent, already locked: parents and queued jobs end `cancelled` in one
    statement (a sent one is revoked after commit); running ones are asked to stop (`cancelling`),
    or with `ask_running` False end `cancelled` too."""
    below = [k for k in locked if k.status not in TERMINAL_STATUSES]
    stop = [
        k
        for k in below
        if not ask_running or k.kind in job_params.PARENT_KINDS or k.status == JobStatus.queued
    ]
    asked = [k for k in below if k not in stop]
    _revoke_after_commit(db, [k for k in stop if k.celery_id is not None])
    _cancel_in_engine_after_commit(db, stop)
    jobs_repo.set_status(db, [k.id for k in stop], JobStatus.cancelled, finished_at=now())
    if fail_ingest:
        _fail_ingests(db, stop, JobStatus.cancelled)
    jobs_repo.set_status(db, [k.id for k in asked], JobStatus.cancelling, finished_at=None)


def _revoke_after_commit(db: Session, jobs: Sequence[Job]) -> None:
    ids = [j.celery_id for j in jobs if j.celery_id is not None]
    if ids:
        db.info.setdefault(_REVOKE, []).extend(ids)


def _cancel_in_engine_after_commit(db: Session, jobs: Sequence[Job]) -> None:
    """A job that ends without success and was tried before: the engine goes on with a job whose caller
    is gone, and could hold the card for hours. It does not mind an id it never had."""
    ids = [
        str(j.public_id)
        for j in jobs
        if j.kind in job_params.ENGINE_JOB_KINDS
        and (j.deliveries or (j.params or {}).get("first_try_at"))
    ]
    if ids and get_settings().engine_url:
        db.info.setdefault(_ENGINE, []).extend(ids)


def queue_of(kind: JobKind) -> str:
    """The queue a job's task is sent to: a batch's fan-out, or the router's queue for its kind."""
    from app.core.celery import queue_for

    return FAN_OUT_QUEUE if kind == JobKind.batch else queue_for(kind)


def queues() -> list[str]:
    """Every queue a job's task can wait in."""
    return sorted({queue_of(kind) for kind in JobKind if kind not in _UNSENT_KINDS})


# Parents that own no task of their own: their children are sent, never they.
_UNSENT_KINDS = job_params.PARENT_KINDS - {JobKind.batch}


def reap_stale(
    db: Session,
    *,
    queued_for: timedelta,
    running_for: timedelta,
    idle_queues: Collection[str],
) -> int:
    """Fail jobs that were sent but never picked up, and running ones whose worker died; one that works in
    the audio engine is sent again instead. Answers how many failed. A queued
    job is lost only when its queue is idle (`claims.idle_queues`: a worker consumes it and took no
    job from it for the grace); one waiting behind a busy queue, or on a queue no worker consumes,
    is left alone. Each one is locked after its parents
    and committed on its own, so the reaper holds one tree at a time."""
    queued_before, running_before = now() - queued_for, now() - running_for
    lost_kinds = sorted(k for k in JobKind if k not in _UNSENT_KINDS and queue_of(k) in idle_queues)
    reaped = 0
    for job_id in jobs_repo.stale_ids(
        db,
        queued_before=queued_before,
        running_before=running_before,
        queued_kinds=lost_kinds,
        untimed=sorted(job_params.PARENT_KINDS),
        limit=REAP_LIMIT,
    ):
        job = lock_lineage(db, job_id, skip_locked=True)
        if job is None:
            db.rollback()
            continue
        if (
            job.status == JobStatus.queued
            and job.celery_id
            and job.updated_at < queued_before
            and job.kind in lost_kinds
        ):
            finish(
                db, job, JobStatus.failed, error="no worker picked the job up; check the workers"
            )
        elif job.status in (JobStatus.running, JobStatus.cancelling) and (
            job.started_at is not None and job.started_at < running_before
        ):
            if job.status == JobStatus.running and job.kind in job_params.ENGINE_KINDS:
                # Its handler is gone, its work may not be: the engine goes on, and the next try finds
                # the job there by its id, or starts it anew. The broker's own second message has the
                # old task id and is dropped. JOB_MAX_DELIVERIES bounds this (`context._take`).
                wait_and_retry(db, job, 0.0)
                db.commit()
                continue
            finish(db, job, JobStatus.failed, error="the worker stopped without reporting back")
        else:
            db.rollback()
            continue
        db.commit()
        reaped += 1
    return reaped


def running_engine_tasks(db: Session) -> dict[int, str]:
    """The jobs that a worker of the engine's queue has, and the task each runs under."""
    return jobs_repo.running_tasks(db, job_params.ENGINE_KINDS, limit=REAP_LIMIT)


def resend_lost(db: Session, seen: Mapping[int, str], at_work: Collection[str]) -> int:
    """Send the jobs of `seen` again whose task is not `at_work`: their worker was killed. `seen` was read
    before the workers were asked, so a job that ended or runs under another task by now is left alone.
    Should a worker have one all the same, the first of the two tries to write ends the other
    (`context.lock_running`). JOB_MAX_DELIVERIES bounds this (`context._take`)."""
    sent = 0
    for job_id, task_id in seen.items():
        if task_id in at_work:
            continue
        job = lock_lineage(db, job_id, skip_locked=True)
        if job is None or job.status != JobStatus.running or job.celery_id != task_id:
            db.rollback()
            continue
        wait_and_retry(db, job, 0.0)
        db.commit()
        sent += 1
    return sent
