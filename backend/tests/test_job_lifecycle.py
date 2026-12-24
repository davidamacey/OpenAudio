"""Job lifecycle rules without a database (hardening plan, lane A): cancel reaches every job of the
tree, every path locks a parent before its child, and a batch keeps at most a wave of chains queued.
The same rules against PostgreSQL are in tests/db/test_jobs_flow.py."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.enums import TERMINAL_STATUSES, JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job
from app.jobs import flow
from app.repositories import recordings as rec_repo
from app.schemas.recordings import BatchRequest
from app.services import jobs as jobs_service
from app.services import views, work
from app.workers import context
from tests.job_fakes import FakeDb, FakeJobs, scope

WAVE = 8
FAN_OUT = "openaudio.fan_out_batch"
ALL_IDLE = frozenset(flow.queues())


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    return FakeJobs().install(monkeypatch)


@pytest.fixture
def db(fake: FakeJobs) -> FakeDb:
    return FakeDb(fake)


def _session(db: FakeDb) -> Session:
    return cast(Session, db)


def _chain(fake: FakeJobs, parent: Job | None, *, first: JobStatus, sent: bool) -> Job:
    """An analyze chain on recording 1: a first step (`first`) and a second that was never sent."""
    chain = fake.new(
        JobKind.analyze,
        status=JobStatus.running if sent else JobStatus.queued,
        parent=parent,
        recording_id=1,
    )
    fake.new(
        JobKind.vad, status=first, parent=chain, recording_id=1, celery_id="c" if sent else None
    )
    fake.new(JobKind.diarization, parent=chain, recording_id=1)
    return chain


def _tree(fake: FakeJobs) -> tuple[Job, Job, Job]:
    """A running batch of two analyze chains: one with a running first step, one queued."""
    batch = fake.new(JobKind.batch, status=JobStatus.running)
    running = _chain(fake, batch, first=JobStatus.running, sent=True)
    queued = _chain(fake, batch, first=JobStatus.queued, sent=True)
    return batch, running, queued


# --- (1) cancel walks the whole tree ---------------------------------------------------------


def test_cancelling_a_batch_reaches_the_steps_of_every_chain(fake: FakeJobs, db: FakeDb) -> None:
    batch, running, queued = _tree(fake)
    flow.cancel(_session(db), batch)
    statuses = [leaf.status for leaf in fake.leaves(batch)]
    assert JobStatus.queued not in statuses, statuses
    assert set(statuses) <= {JobStatus.cancelled, JobStatus.cancelling}
    assert fake.kids(running)[0].status == JobStatus.cancelling
    assert batch.status == running.status == queued.status == JobStatus.cancelled


def test_cancel_revokes_the_sent_queued_steps_after_commit(fake: FakeJobs, db: FakeDb) -> None:
    batch, _running, queued = _tree(fake)
    flow.cancel(_session(db), batch)
    assert db.info[flow._REVOKE] == [fake.kids(queued)[0].celery_id]


def test_cancelling_one_chain_of_a_batch_lets_the_batch_go_on(fake: FakeJobs, db: FakeDb) -> None:
    batch = fake.new(JobKind.batch, status=JobStatus.running)
    chains = [_chain(fake, batch, first=JobStatus.queued, sent=i < WAVE) for i in range(WAVE + 1)]
    flow.cancel(_session(db), chains[0])
    assert chains[0].status == JobStatus.cancelled
    assert batch.status == JobStatus.running
    assert fake.kids(chains[WAVE])[0].celery_id is not None, "the next chain should start"


# --- (2) one lock order: parent before child ---------------------------------------------------


def test_ending_a_step_locks_its_parents_first(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    _batch, running, _queued = _tree(fake)
    step = fake.kids(running)[0]
    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    context._end(step.id, JobStatus.succeeded)
    assert step.status == JobStatus.succeeded
    fake.assert_parents_locked_first()


def test_claiming_a_cancelled_step_locks_its_parents_first(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    _batch, running, _queued = _tree(fake)
    step = fake.kids(running)[0]
    step.status = JobStatus.cancelling
    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    assert context._claim(step.id, get_settings()) is None
    assert step.status == JobStatus.cancelled
    fake.assert_parents_locked_first()


def test_cancelling_a_chain_inside_a_batch_locks_the_batch_first(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    _batch, running, _queued = _tree(fake)
    monkeypatch.setattr(views, "job", lambda _db, job: job)
    jobs_service.cancel_job(_session(db), running.public_id)
    assert running.status == JobStatus.cancelled
    fake.assert_parents_locked_first()


def test_the_reaper_locks_parents_before_the_stale_step(fake: FakeJobs, db: FakeDb) -> None:
    _batch, _running, queued = _tree(fake)
    step = fake.kids(queued)[0]
    step.updated_at = datetime.now(UTC) - timedelta(days=2)
    fake.stale_rows = [step.id]
    reaped = flow.reap_stale(
        _session(db),
        queued_for=timedelta(hours=1),
        running_for=timedelta(hours=1),
        idle_queues=ALL_IDLE,
    )
    assert reaped == 1 and step.status == JobStatus.failed
    fake.assert_parents_locked_first()


# --- (3) waves ---------------------------------------------------------------------------------


def _active(kids: list[Job]) -> int:
    return sum(
        1
        for k in kids
        if k.status not in TERMINAL_STATUSES
        and (k.status != JobStatus.queued or k.celery_id is not None)
    )


def test_a_batch_keeps_at_most_a_wave_of_jobs_queued(fake: FakeJobs, db: FakeDb) -> None:
    assert get_settings().batch_wave_size == WAVE
    batch = fake.new(JobKind.batch)
    for _ in range(20):
        fake.new(JobKind.enhance, parent=batch, recording_id=1)
    flow.start_children(_session(db), batch)
    assert len(db.sent()) == WAVE
    while (kids := fake.kids(batch)) and batch.status not in TERMINAL_STATUSES:
        assert _active(kids) <= WAVE
        nxt = next(k for k in kids if k.celery_id is not None and k.status == JobStatus.queued)
        flow.finish(_session(db), nxt, JobStatus.succeeded)
    assert len(db.sent()) == 20 and batch.status == JobStatus.succeeded


def test_a_wave_of_chains_reads_their_steps_once(fake: FakeJobs, db: FakeDb) -> None:
    batch = fake.new(JobKind.batch)
    for _ in range(12):
        chain = fake.new(JobKind.analyze, parent=batch, recording_id=1)
        fake.new(JobKind.vad, parent=chain, recording_id=1)
        fake.new(JobKind.diarization, parent=chain, recording_id=1)
    flow.start_children(_session(db), batch)
    assert [name for name, *_ in db.sent()] == ["openaudio.vad"] * WAVE
    assert fake.reads <= 2, f"{fake.reads} reads of children for one wave"


def test_a_batch_request_queues_one_fan_out_task(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    recs = [fake.recording(RecordingStatus.ready) for _ in range(50)]
    monkeypatch.setattr(
        rec_repo, "ids_for_public", lambda _db, _ids: {r.public_id: r.id for r in recs}
    )
    monkeypatch.setattr(rec_repo, "by_ids", lambda _db, _ids: recs)
    monkeypatch.setattr(views, "job", lambda _db, job: job)
    out: Any = work.batch(
        _session(db),
        BatchRequest(recording_ids=[r.public_id for r in recs], operation="clean"),
        via=RequestedVia.ui,
    )
    assert [type(o).__name__ for o in db.added] == ["Job"], "the request creates the parent only"
    assert db.sent() == [(FAN_OUT, "cpu", out.id, str(out.public_id), 0.0)]
    assert out.celery_id == str(out.public_id)
    assert out.params["recording_ids"] == [str(r.public_id) for r in recs]


def test_the_fan_out_creates_the_chains_and_starts_one_wave(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    recs = [fake.recording(RecordingStatus.ready) for _ in range(10)]
    monkeypatch.setattr(
        rec_repo, "ids_for_public", lambda _db, _ids: {r.public_id: r.id for r in recs}
    )
    monkeypatch.setattr(rec_repo, "by_ids", lambda _db, _ids: recs)
    batch = fake.new(
        JobKind.batch,
        params={
            "operation": "analyze",
            "params": {"steps": ["vad"]},
            "recording_ids": [str(r.public_id) for r in recs],
        },
        celery_id="fan-out",
    )
    work.expand_batch(_session(db), batch.id, frozenset())
    chains = fake.kids(batch)
    assert [c.kind for c in chains] == [JobKind.analyze] * 10
    assert all([s.kind for s in fake.kids(c)] == [JobKind.vad] for c in chains)
    assert len(db.sent()) == WAVE and batch.status == JobStatus.running
    work.expand_batch(_session(db), batch.id, frozenset())
    assert len(fake.kids(batch)) == 10, "a redelivered fan-out adds nothing"


# --- review item 2: a stopped ingest fails its recording --------------------------------------


@pytest.mark.parametrize("kind", [JobKind.ingest, JobKind.url_import])
def test_cancelling_a_pipeline_before_its_ingest_starts_fails_the_recording(
    fake: FakeJobs, db: FakeDb, kind: JobKind
) -> None:
    rec = fake.recording(RecordingStatus.ingesting)
    pipeline = fake.new(JobKind.pipeline, status=JobStatus.running, recording_id=rec.id)
    ingest = fake.new(kind, parent=pipeline, recording_id=rec.id, celery_id="c")
    fake.new(JobKind.vad, parent=pipeline, recording_id=rec.id)
    flow.cancel(_session(db), pipeline)
    assert ingest.status == JobStatus.cancelled
    assert rec.status == RecordingStatus.failed and "cancelled" in (rec.error or "")


def test_cancelling_a_running_ingest_leaves_its_recording_to_the_worker(
    fake: FakeJobs, db: FakeDb
) -> None:
    rec = fake.recording(RecordingStatus.ingesting)
    pipeline = fake.new(JobKind.pipeline, status=JobStatus.running, recording_id=rec.id)
    fake.new(JobKind.ingest, status=JobStatus.running, parent=pipeline, recording_id=rec.id)
    flow.cancel(_session(db), pipeline)
    assert rec.status == RecordingStatus.ingesting


# --- review item 3: a batch advances on counts, not on every child row ------------------------


def test_a_finished_chain_does_not_read_every_child_of_its_batch(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    batch = fake.new(JobKind.batch, status=JobStatus.running)
    for i in range(WAVE + 3):
        fake.new(JobKind.enhance, parent=batch, recording_id=1, celery_id="c" if i < WAVE else None)
    first = fake.kids(batch)[0]
    whole = fake.children

    def children(_db: Any, parent_id: int) -> list[Job]:
        assert parent_id != batch.id, "the batch read every child row"
        return whole(_db, parent_id)

    monkeypatch.setattr(flow.jobs_repo, "children", children)
    flow.finish(_session(db), first, JobStatus.succeeded)
    assert [k.celery_id is not None for k in fake.kids(batch)].count(True) == WAVE + 1
    assert batch.progress == pytest.approx(1 / (WAVE + 3))


def test_a_batch_ends_with_its_count_and_first_failure(fake: FakeJobs, db: FakeDb) -> None:
    batch = fake.new(JobKind.batch, status=JobStatus.running)
    kids = [fake.new(JobKind.enhance, parent=batch, recording_id=1, celery_id="c") for _ in "abc"]
    flow.finish(_session(db), kids[0], JobStatus.succeeded)
    flow.finish(_session(db), kids[1], JobStatus.failed, error="bad file")
    flow.finish(_session(db), kids[2], JobStatus.succeeded)
    assert batch.status == JobStatus.failed and batch.summary == "2 of 3 recordings done."
    assert batch.error == "1 failed or were cancelled; first: bad file"
