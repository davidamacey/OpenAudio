"""Job flow against the real schema: chains, skips, batches, cancel, retry, delivery limit, reaper
(plan 6: Jobs) and the re-run rule (plan 6: VAD, Diarization)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.enums import JobKind, JobStatus, Layer, ModelTask, RequestedVia, Source
from app.db.models import Annotation, Job
from app.jobs import flow
from app.jobs.params import StepParams
from app.repositories import analysis as analysis_repo
from app.repositories import jobs as jobs_repo
from app.schemas.recordings import AnalyzeOptions, AnalyzeRequest, BatchRequest, CleanRequest
from app.services import jobs as jobs_service
from app.services import work
from app.workers import context
from tests.db import factories

pytestmark = pytest.mark.db
UI = RequestedVia.ui


def kinds(sent: list[tuple[str, str, int]]) -> list[str]:
    return [name.removeprefix("openaudio.") for name, _, _ in sent]


def test_analyze_runs_steps_in_dependency_order_one_at_a_time(db: Session, sent: list) -> None:
    rec = factories.recording(db)
    job = work.analyze(
        db, rec.public_id, AnalyzeRequest(steps=["emotion", "diarization", "vad"]), via=UI
    )
    assert [s.kind for s in job.steps] == [JobKind.vad, JobKind.diarization, JobKind.emotion]
    assert kinds(sent) == ["vad"]
    parent = jobs_repo.by_public_id(db, job.id)
    assert parent is not None
    steps = jobs_repo.children(db, parent.id)
    flow.finish(db, steps[0], JobStatus.succeeded, summary="VAD done.")
    db.commit()
    assert kinds(sent) == ["vad", "diarization"]
    assert sent[-1][1] == "gpu"


def test_a_failed_step_skips_the_rest_and_fails_the_parent(db: Session, sent: list) -> None:
    rec = factories.recording(db)
    job = work.analyze(
        db, rec.public_id, AnalyzeRequest(steps=["vad", "diarization", "emotion"]), via=UI
    )
    parent = jobs_repo.by_public_id(db, job.id)
    assert parent is not None
    steps = jobs_repo.children(db, parent.id)
    flow.finish(db, steps[0], JobStatus.failed, error="boom")
    db.commit()
    db.refresh(parent)
    assert parent.status == JobStatus.failed and "vad failed: boom" in (parent.error or "")
    assert [s.status for s in jobs_repo.children(db, parent.id)] == [
        JobStatus.failed,
        JobStatus.skipped,
        JobStatus.skipped,
    ]


def test_batch_runs_children_side_by_side_and_counts(db: Session, sent: list) -> None:
    recs = [factories.recording(db) for _ in range(3)]
    job = work.batch(
        db,
        BatchRequest(
            recording_ids=[r.public_id for r in recs], operation="clean", params={"strength": 0.7}
        ),
        via=UI,
    )
    assert kinds(sent) == ["enhance"] * 3
    parent = jobs_repo.by_public_id(db, job.id)
    assert parent is not None
    kids = jobs_repo.children(db, parent.id)
    for kid in kids[:2]:
        flow.finish(db, kid, JobStatus.succeeded)
    flow.finish(db, kids[2], JobStatus.failed, error="x")
    db.commit()
    db.refresh(parent)
    assert parent.status == JobStatus.failed and parent.summary == "2 of 3 recordings done."


def test_cancel_a_queued_job_and_retry_it_with_the_same_params(db: Session, sent: list) -> None:
    rec = factories.recording(db)
    job = work.clean(db, rec.public_id, CleanRequest(strength=0.4, normalize_lufs=-16), via=UI)
    cancelled = jobs_service.cancel_job(db, job.id)
    assert cancelled.status == JobStatus.cancelled
    retried = jobs_service.retry_job(db, job.id)
    assert retried.id != job.id and retried.params == job.params
    assert retried.requested_via == RequestedVia.retry


def test_running_jobs_are_asked_to_stop(db: Session) -> None:
    rec = factories.recording(db)
    job = flow.create(
        db, JobKind.vad, StepParams(options=AnalyzeOptions()), via=UI, recording_id=rec.id
    )
    job.status = JobStatus.running
    db.flush()
    flow.cancel(db, job)
    assert job.status == JobStatus.cancelling


def test_a_poison_file_fails_after_the_delivery_limit(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = factories.recording(db)
    job = flow.create(db, JobKind.vad, StepParams(), via=UI, recording_id=rec.id)
    job.deliveries = 2
    db.commit()

    class Scope:
        def __enter__(self) -> Session:
            return db

        def __exit__(self, *exc: object) -> None:
            db.flush()

    monkeypatch.setattr(context, "session_scope", Scope)
    settings = context.get_settings()
    assert context._claim(job.id, settings) is None
    db.refresh(job)
    assert job.status == JobStatus.failed and "not retrying" in (job.error or "")


def test_reaper_fails_lost_jobs_only(db: Session) -> None:
    rec = factories.recording(db)
    old = datetime.now(UTC) - timedelta(days=2)
    lost = flow.create(db, JobKind.vad, StepParams(), via=UI, recording_id=rec.id)
    lost.celery_id = "x"
    waiting = flow.create(db, JobKind.vad, StepParams(), via=UI, recording_id=rec.id)
    db.flush()
    db.execute(Job.__table__.update().where(Job.id == lost.id).values(updated_at=old))
    assert flow.reap_stale(db, queued_for=timedelta(hours=1), running_for=timedelta(hours=1)) == 1
    db.refresh(lost)
    db.refresh(waiting)
    assert lost.status == JobStatus.failed and waiting.status == JobStatus.queued


def _model_rows(db: Session, recording_id: int, layer: Layer) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(Annotation)
            .where(Annotation.recording_id == recording_id, Annotation.layer == layer)
        )
        or 0
    )


def test_rerun_replaces_model_rows_and_keeps_edited_ones(db: Session) -> None:
    """VAD twice leaves the row count unchanged; a hand-edited row survives a re-run."""
    rec = factories.recording(db)

    def vad_run(n: int) -> int:
        run = factories.run(db, rec, ModelTask.vad)
        analysis_repo.add_annotations(
            db,
            [
                {
                    "recording_id": rec.id,
                    "layer": Layer.speech,
                    "run_id": run.id,
                    "source": Source.model,
                    "start_s": float(i),
                    "end_s": i + 0.5,
                    "attrs": {},
                }
                for i in range(n)
            ],
        )
        analysis_repo.make_current(db, run.id)
        return run.id

    first = vad_run(5)
    edited = db.scalars(select(Annotation).where(Annotation.run_id == first).limit(1)).one()
    edited.source = Source.model_edited
    db.flush()
    vad_run(5)
    assert _model_rows(db, rec.id, Layer.speech) == 6  # 5 new + the edited one
    vad_run(5)
    assert _model_rows(db, rec.id, Layer.speech) == 6
    current = analysis_repo.current_run(db, rec.id, ModelTask.vad)
    assert current is not None and current.id != first
