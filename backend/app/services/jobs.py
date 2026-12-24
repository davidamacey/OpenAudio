"""Jobs: list, read, cancel (cooperative for running ones), retry with the same parameters."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, NotFound
from app.db.enums import JobKind, JobStatus, RequestedVia
from app.db.models import Job
from app.engine.capability import SOUND
from app.engine.reasons import NOT_DEPLOYED, off_in_words
from app.jobs import flow
from app.jobs.params import (
    PARENT_KINDS,
    STEP_KINDS,
    AnalyzeParams,
    BatchParams,
    EngineParams,
)
from app.repositories import jobs as repo
from app.repositories import recordings as rec_repo
from app.repositories.paging import decode_cursor, encode_cursor, split_page
from app.schemas.common import Page
from app.schemas.jobs import Job as JobOut
from app.services import ask as ask_service
from app.services import engine_steps, views

RETRYABLE = frozenset({JobStatus.failed, JobStatus.cancelled, JobStatus.skipped})


def get_row(db: Session, job_id: UUID) -> Job:
    job = repo.by_public_id(db, job_id)
    if job is None:
        raise NotFound("job not found")
    return job


def list_jobs(
    db: Session,
    *,
    status: JobStatus | None,
    recording: UUID | None,
    kind: JobKind | None,
    cursor: str | None,
    limit: int,
) -> Page[JobOut]:
    recording_id = None
    if recording is not None:
        rec = rec_repo.by_public_id(db, recording)
        if rec is None:
            raise NotFound("recording not found")
        recording_id = rec.id
    after = decode_cursor(cursor)
    rows, more = split_page(
        repo.list_page(
            db,
            status=status,
            recording_id=recording_id,
            kind=kind,
            after=after,
            limit=limit,
        ),
        limit,
    )
    nxt = encode_cursor(rows[-1].public_id) if more else None
    return Page(items=views.jobs(db, rows), next_cursor=nxt)


def get_job(db: Session, job_id: UUID) -> JobOut:
    return views.job(db, get_row(db, job_id))


def cancel_job(db: Session, job_id: UUID) -> JobOut:
    """Lock the job's parents, then the job (one lock order with the workers), then cancel."""
    job = flow.lock_lineage(db, get_row(db, job_id).id)
    if job is None:
        raise NotFound("job not found")
    flow.cancel(db, job)
    db.commit()
    return views.job(db, job)


def retry_job(db: Session, job_id: UUID) -> JobOut:
    """A new job of the same kind, recording and parameters (BE H4). Ingest retries re-ingest."""
    old = get_row(db, job_id)
    if old.status not in RETRYABLE:
        raise Conflict(
            f"only failed, cancelled or skipped jobs can be retried (this one is {old.status.value})"
        )
    if old.kind == JobKind.batch:
        from app.services import work

        batch_params = BatchParams.model_validate(old.params)
        if batch_params.recordings == "listed" and not batch_params.recording_ids:
            # A batch queued before batches stored their recordings: take its children's.
            kids = repo.children(db, old.id)
            rows = rec_repo.by_ids(db, [k.recording_id for k in kids if k.recording_id])
            batch_params.recording_ids = [r.public_id for r in rows]
        parent = work.queue_batch(db, batch_params, via=RequestedVia.retry)
        db.commit()
        return views.job(db, parent)
    if old.kind == JobKind.analyze:
        from app.services.work import build_analyze_chain

        if old.recording_id is None:
            raise Conflict("the job's recording is gone")
        chain_params = AnalyzeParams.model_validate(old.params)
        chain = build_analyze_chain(
            db,
            old.recording_id,
            chain_params.steps,
            chain_params.options,
            via=RequestedVia.retry,
        )
        flow.start_children(db, chain)
        db.commit()
        return views.job(db, chain)
    if old.kind in PARENT_KINDS:
        raise Conflict(f"{old.kind.value} jobs cannot be retried")
    if old.kind == JobKind.ingest and old.recording_id is not None:
        _ingest_again(db, old.id, old.recording_id)
    if old.kind in ask_service.LISTEN_KINDS and (
        why := ask_service.listen_off_reason(get_settings())
    ):
        raise Conflict(why, code="not_ready")
    if old.kind in SOUND and not get_settings().has_sound_engine:
        raise Conflict(off_in_words(old.kind, NOT_DEPLOYED), code="not_ready")
    # How long the old one waited for the engine says nothing about this one.
    kind, params = (
        old.kind,
        {k: v for k, v in old.params.items() if k not in EngineParams.model_fields},
    )
    # A step that ran here before there was an engine is the engine's now.
    for step in engine_steps.on_engine():
        if kind == STEP_KINDS[step] != JobKind.understand:
            kind, params = JobKind.understand, {**params, "steps": [step]}
            break
    job = flow.create(
        db,
        kind,
        params,
        via=RequestedVia.retry,
        recording_id=old.recording_id,
        collection_id=old.collection_id,
    )
    flow.enqueue(db, job)
    db.commit()
    return views.job(db, job)


def _ingest_again(db: Session, job_id: int, recording_id: int) -> None:
    """A retried ingest takes the re-upload rule (`ingest.ingest_again`) on the locked recording,
    locked after the job (jobs before recordings): only a failed recording is ingested again. One
    re-uploaded (ingesting) or ingested (ready) since is refused, not ingested twice."""
    from app.services.ingest import ingest_again

    if flow.lock_lineage(db, job_id) is None:
        raise NotFound("job not found")
    rec = rec_repo.lock(db, recording_id)
    if rec is None:
        raise Conflict("the job's recording is gone")
    if not ingest_again(rec):
        raise Conflict(
            f"the recording is {rec.status.value}; only a failed recording is ingested again"
        )
