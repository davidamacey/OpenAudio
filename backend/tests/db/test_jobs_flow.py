"""Job flow against the real schema: chains, skips, batches, cancel, retry, delivery limit, reaper
(plan 6: Jobs), the re-run rule (plan 6: VAD, Diarization), and the hardening plan's lane A: cancel
of a whole tree, one lock order, batches in waves. The same rules without a database are in
tests/test_job_lifecycle.py."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.enums import (
    TERMINAL_STATUSES,
    JobKind,
    JobStatus,
    Layer,
    ModelTask,
    RequestedVia,
    Source,
)
from app.db.models import Annotation, Job
from app.db.session import session_scope
from app.jobs import flow
from app.jobs.params import StepParams
from app.repositories import analysis as analysis_repo
from app.repositories import jobs as jobs_repo
from app.schemas.recordings import AnalyzeOptions, AnalyzeRequest, BatchRequest, CleanRequest
from app.schemas.system import AnalysisSettings
from app.services import analysis_defaults, work
from app.services import jobs as jobs_service
from app.workers import context
from tests.db import factories

pytestmark = pytest.mark.db
UI = RequestedVia.ui
# No worker has taken a job from any queue for the grace: every sent, unclaimed job is lost.
ALL_IDLE = frozenset(flow.queues())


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


@pytest.mark.usefixtures("sound_engine")
def test_batch_runs_children_side_by_side_and_counts(db: Session, sent: list) -> None:
    recs = [factories.recording(db) for _ in range(3)]
    job = work.batch(
        db,
        BatchRequest(
            recording_ids=[r.public_id for r in recs], operation="clean", params={"strength": 0.7}
        ),
        via=UI,
    )
    assert kinds(sent) == ["fan_out_batch"] and job.steps == []
    parent = jobs_repo.by_public_id(db, job.id)
    assert parent is not None
    work.expand_batch(db, parent.id)
    db.commit()
    assert kinds(sent) == ["fan_out_batch"] + ["enhance"] * 3
    kids = jobs_repo.children(db, parent.id)
    for kid in kids[:2]:
        flow.finish(db, kid, JobStatus.succeeded)
    flow.finish(db, kids[2], JobStatus.failed, error="x")
    db.commit()
    db.refresh(parent)
    assert parent.status == JobStatus.failed and parent.summary == "2 of 3 recordings done."


@pytest.mark.usefixtures("sound_engine")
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
    assert (
        flow.reap_stale(
            db, queued_for=timedelta(hours=1), running_for=timedelta(hours=1), idle_queues=ALL_IDLE
        )
        == 1
    )
    db.refresh(lost)
    db.refresh(waiting)
    assert lost.status == JobStatus.failed and waiting.status == JobStatus.queued


def test_the_reaper_leaves_a_job_waiting_on_a_busy_queue(db: Session) -> None:
    rec = factories.recording(db)
    behind = flow.create(db, JobKind.diarization, StepParams(), via=UI, recording_id=rec.id)
    behind.celery_id = "x"
    db.flush()
    old = datetime.now(UTC) - timedelta(days=2)
    db.execute(Job.__table__.update().where(Job.id == behind.id).values(updated_at=old))
    reaped = flow.reap_stale(
        db, queued_for=timedelta(hours=1), running_for=timedelta(hours=1), idle_queues={"cpu"}
    )
    db.refresh(behind)
    assert reaped == 0 and behind.status == JobStatus.queued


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


# --- hardening plan, lane A ---------------------------------------------------------------------


@pytest.mark.parametrize("named", [False, True])
def test_an_analysis_without_options_has_the_saved_ones(
    db: Session, sent: list, named: bool
) -> None:
    """One recording and a batch alike; options that are named are the caller's alone."""
    saved = AnalysisSettings(options=AnalyzeOptions(event_threshold=0.55, language="de"))
    analysis_defaults.save(db, saved)
    options = AnalyzeOptions(event_threshold=0.2)
    expected = (options if named else saved.options).model_dump(mode="json")
    rec = factories.recording(db)
    body = AnalyzeRequest(steps=["vad"], **({"options": options} if named else {}))
    one = work.analyze(db, rec.public_id, body, via=UI)
    out = work.batch(
        db,
        BatchRequest(
            recording_ids=[rec.public_id],
            operation="analyze",
            params=body.model_dump(mode="json", exclude_unset=True),
        ),
        via=UI,
    )
    batch = jobs_repo.by_public_id(db, out.id)
    assert batch is not None
    work.expand_batch(db, batch.id)
    [chain] = jobs_repo.children(db, batch.id)
    for parent in (jobs_repo.by_public_id(db, one.id), chain):
        assert parent is not None and parent.params["options"] == expected
        assert [k.params["options"] for k in jobs_repo.children(db, parent.id)] == [expected]


def _analyze_batch(db: Session, n: int, steps: list[str]) -> Job:
    recs = [factories.recording(db) for _ in range(n)]
    out = work.batch(
        db,
        BatchRequest(
            recording_ids=[r.public_id for r in recs], operation="analyze", params={"steps": steps}
        ),
        via=UI,
    )
    parent = jobs_repo.by_public_id(db, out.id)
    assert parent is not None
    work.expand_batch(db, parent.id)
    db.commit()
    return parent


def _leaves(db: Session, top: Job) -> list[Job]:
    ids = jobs_repo.descendant_ids(db, top.id)
    rows = db.scalars(select(Job).where(Job.id.in_(ids)).execution_options(populate_existing=True))
    return [j for j in rows if j.kind not in (JobKind.analyze, JobKind.batch)]


def test_cancelling_a_batch_of_two_chains_leaves_no_step_queued(db: Session, sent: list) -> None:
    batch = _analyze_batch(db, 2, ["vad", "diarization"])
    first = jobs_repo.children(db, jobs_repo.children(db, batch.id)[0].id)[0]
    first.status = JobStatus.running
    db.commit()
    jobs_service.cancel_job(db, batch.public_id)
    leaves = _leaves(db, batch)
    assert len(leaves) == 4
    assert all(j.status in (JobStatus.cancelled, JobStatus.cancelling) for j in leaves)
    db.refresh(batch)
    assert batch.status == JobStatus.cancelled


def test_a_batch_queues_at_most_a_wave(db: Session, sent: list) -> None:
    wave = get_settings().batch_wave_size
    batch = _analyze_batch(db, wave + 4, ["vad"])
    queued = [j for j in _leaves(db, batch) if j.celery_id is not None]
    assert len(queued) == wave and kinds(sent) == ["fan_out_batch"] + ["vad"] * wave
    flow.finish(db, queued[0], JobStatus.succeeded)
    db.commit()
    assert len([j for j in _leaves(db, batch) if j.celery_id is not None]) == wave + 1


def test_a_batch_request_does_not_grow_with_its_recordings(
    db: Session, sent: list, queries: Callable[[], AbstractContextManager[list[str]]]
) -> None:
    def statements(n: int) -> int:
        recs = [factories.recording(db) for _ in range(n)]
        body = BatchRequest(
            recording_ids=[r.public_id for r in recs],
            operation="analyze",
            params={"steps": ["vad", "diarization"]},
        )
        with queries() as seen:
            work.batch(db, body, via=UI)
        return len(seen)

    assert statements(50) == statements(5)


@pytest.mark.usefixtures("sound_engine")
def test_a_lost_fan_out_send_is_reaped(db: Session) -> None:
    def broker_down(*_: object) -> None:
        raise OSError("broker down")

    previous = flow.set_sender(broker_down)
    try:
        out = work.batch(
            db,
            BatchRequest(recording_ids=[factories.recording(db).public_id], operation="clean"),
            via=UI,
        )
    finally:
        flow.set_sender(previous)
    parent = jobs_repo.by_public_id(db, out.id)
    assert parent is not None and parent.status == JobStatus.queued and parent.celery_id
    old = datetime.now(UTC) - timedelta(days=2)
    db.execute(Job.__table__.update().where(Job.id == parent.id).values(updated_at=old))
    assert (
        flow.reap_stale(
            db, queued_for=timedelta(hours=1), running_for=timedelta(hours=1), idle_queues=ALL_IDLE
        )
        == 1
    )
    db.refresh(parent)
    assert parent.status == JobStatus.failed and "no worker" in (parent.error or "")


def test_a_cancel_and_a_step_ending_at_once_both_finish(
    committed: Callable[[], Session], sent: list
) -> None:
    """Real transactions: a user cancels a batch while a worker ends one of its steps. With one
    lock order (parent first) one waits for the other; neither is chosen as a deadlock victim."""
    db = committed()
    batch = _analyze_batch(db, 2, ["vad", "diarization"])
    chains = jobs_repo.children(db, batch.id)
    step = jobs_repo.children(db, chains[0].id)[0]
    step.status = JobStatus.running
    db.commit()
    batch_public, step_id = batch.public_id, step.id
    start = threading.Barrier(2)

    def cancel() -> None:
        with session_scope() as s:
            start.wait(timeout=10)
            jobs_service.cancel_job(s, batch_public)

    def end_step() -> None:
        start.wait(timeout=10)
        context._end(step_id, JobStatus.succeeded, summary="VAD done.")

    with ThreadPoolExecutor(2) as pool:
        done = [pool.submit(cancel), pool.submit(end_step)]
        for future in done:
            future.result(timeout=30)  # raises a deadlock error if one happened
    check = committed()
    final = jobs_repo.by_public_id(check, batch_public)
    assert final is not None and final.status == JobStatus.cancelled
    assert all(
        j.status in TERMINAL_STATUSES | {JobStatus.cancelling} for j in _leaves(check, final)
    )


# --- review item 3: a batch advances on counts ----------------------------------------------------


def test_a_finished_chain_costs_the_same_in_a_small_and_a_large_batch(
    db: Session, sent: list, queries: Callable[[], AbstractContextManager[list[str]]]
) -> None:
    def statements(n: int) -> int:
        batch = _analyze_batch(db, n, ["vad"])
        step = next(j for j in _leaves(db, batch) if j.celery_id is not None)
        flow.lock_lineage(db, step.id)
        with queries() as seen:
            flow.finish(db, step, JobStatus.succeeded)
        db.commit()
        return len(seen)

    wave = get_settings().batch_wave_size
    assert statements(wave + 2) == statements(wave + 60)


def test_a_batch_counts_its_children_in_sql(db: Session, sent: list) -> None:
    batch = _analyze_batch(db, 3, ["vad"])
    counts = jobs_repo.child_counts(db, batch.id)
    assert (counts.total, counts.succeeded, counts.ended, counts.active) == (3, 0, 0, 3)
    chain = jobs_repo.children(db, batch.id)[0]
    step = jobs_repo.children(db, chain.id)[0]
    flow.finish(db, step, JobStatus.failed, error="bad file")
    db.commit()
    counts = jobs_repo.child_counts(db, batch.id)
    assert (counts.total, counts.ended, counts.active) == (3, 1, 2)
    assert jobs_repo.first_unsuccessful_child(db, batch.id) == (JobStatus.failed, chain.error)
    assert jobs_repo.unstarted_children(db, batch.id, 5) == []
