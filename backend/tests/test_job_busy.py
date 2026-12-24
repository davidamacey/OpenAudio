"""A job the engine has no room for goes back to its queue, and is still one job for its parent, for a
cancel and for the limit on deliveries."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.enums import JobKind, JobStatus
from app.db.models import Job
from app.jobs import claims, flow
from app.workers import context
from app.workers.context import JobBusy, JobFailed, execute
from tests.job_fakes import FakeDb, FakeJobs, scope

START = datetime(2026, 1, 1, tzinfo=UTC)
PARAMS = {"steps": ["events"]}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    return FakeJobs().install(monkeypatch)


@pytest.fixture
def db(fake: FakeJobs, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeDb:
    db = FakeDb(fake)
    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    monkeypatch.setattr(get_settings(), "scratch_dir", tmp_path)
    monkeypatch.setattr(claims, "record", lambda _queue: None)
    monkeypatch.setattr(flow, "now", lambda: START)
    return db


def busy(after_s: float = 7.0, **kw: Any) -> Callable[[Any], None]:
    def handler(_ctx: Any) -> None:
        raise JobBusy("the engine is busy", after_s, **kw)

    return handler


def chain(fake: FakeJobs) -> tuple[Job, Job, Job]:
    parent = fake.new(JobKind.analyze, status=JobStatus.running)
    first = fake.new(JobKind.understand, parent=parent, params=PARAMS)
    first.celery_id = str(first.public_id)
    return parent, first, fake.new(JobKind.features, parent=parent)


def test_a_busy_job_is_queued_again_after_the_wait(fake: FakeJobs, db: FakeDb) -> None:
    parent, job, after = chain(fake)
    execute(job.id, busy(7.0))
    assert job.status == JobStatus.queued and job.started_at is None
    assert job.deliveries == 0, "waiting is no failed try"
    assert job.params["first_try_at"] is not None
    [(name, queue, job_id, task_id, delay_s)] = db.sent()
    assert (name, queue, job_id, delay_s) == ("openaudio.understand", "engine", job.id, 7.0)
    assert task_id == job.celery_id != str(job.public_id), "a revoked id would drop the new task"
    assert parent.status == JobStatus.running and after.celery_id is None


def test_a_busy_job_runs_when_there_is_room(fake: FakeJobs, db: FakeDb) -> None:
    parent, job, after = chain(fake)
    for _ in range(5):  # more often than the limit on deliveries
        execute(job.id, busy())
    execute(job.id, lambda _ctx: None)
    assert job.status == JobStatus.succeeded
    assert after.celery_id is not None and parent.status == JobStatus.running


def test_a_parent_does_not_go_on_while_a_step_waits(fake: FakeJobs, db: FakeDb) -> None:
    parent, job, after = chain(fake)
    execute(job.id, busy())
    flow.on_child_finished(cast(Session, db), parent)
    assert parent.status == JobStatus.running and after.celery_id is None


def test_a_waiting_job_can_be_cancelled(fake: FakeJobs, db: FakeDb) -> None:
    _parent, job, _after = chain(fake)
    execute(job.id, busy())
    waiting = job.celery_id
    flow.cancel(cast(Session, db), job)
    assert job.status == JobStatus.cancelled and db.info[flow._REVOKE] == [waiting]
    ran: list[Any] = []
    execute(job.id, ran.append)
    assert ran == [], "the task that comes anyway does nothing"


def test_a_cancel_that_came_while_the_engine_was_asked_ends_the_job(
    fake: FakeJobs, db: FakeDb
) -> None:
    _parent, job, _after = chain(fake)

    def handler(_ctx: Any) -> None:
        job.status = JobStatus.cancelling
        raise JobBusy("the engine is busy", 1.0)

    execute(job.id, handler)
    assert job.status == JobStatus.cancelled and db.sent() == []


@pytest.mark.parametrize(
    ("waited", "status"),
    [
        (timedelta(hours=5, minutes=59), JobStatus.queued),
        (timedelta(hours=6), JobStatus.failed),
    ],
)
def test_after_six_hours_of_waiting_it_fails(
    fake: FakeJobs,
    db: FakeDb,
    monkeypatch: pytest.MonkeyPatch,
    waited: timedelta,
    status: JobStatus,
) -> None:
    _parent, job, _after = chain(fake)
    execute(job.id, busy())
    monkeypatch.setattr(flow, "now", lambda: START + waited)
    execute(job.id, busy())
    assert job.status == status
    if status == JobStatus.failed:
        assert job.error == "gave up after 6 hours: the engine is busy"


def test_a_broken_engine_counts_as_a_try(fake: FakeJobs, db: FakeDb) -> None:
    parent, job, after = chain(fake)
    execute(job.id, busy(60.0, counted=True))
    assert job.deliveries == 1 and job.status == JobStatus.queued
    execute(job.id, busy())  # waiting for it to start again is none
    assert job.deliveries == 1 and job.status == JobStatus.queued
    execute(job.id, busy(60.0, counted=True))
    assert (job.status, job.error) == (JobStatus.failed, "the engine is busy")
    assert parent.status == JobStatus.running and after.celery_id is not None


def test_a_lost_engine_step_stops_nothing_and_is_told_at_the_end(
    fake: FakeJobs, db: FakeDb
) -> None:
    parent, job, after = chain(fake)

    def fails(_ctx: Any) -> None:
        raise JobFailed("No events result.")

    execute(job.id, fails)
    execute(after.id, lambda _ctx: None)
    assert after.status == JobStatus.succeeded
    assert (parent.status, parent.error) == (
        JobStatus.failed,
        "understand failed: No events result.",
    )


def test_another_step_that_fails_still_stops_the_chain(fake: FakeJobs, db: FakeDb) -> None:
    parent = fake.new(JobKind.analyze, status=JobStatus.running)
    first = fake.new(JobKind.diarization, parent=parent)
    after = fake.new(JobKind.features, parent=parent)
    flow.finish(cast(Session, db), first, JobStatus.failed, error="no memory")
    assert (after.status, parent.status) == (JobStatus.skipped, JobStatus.failed)


def test_a_chain_of_nothing_but_a_skipped_step_is_skipped(fake: FakeJobs, db: FakeDb) -> None:
    parent = fake.new(JobKind.analyze, status=JobStatus.running)
    only = fake.new(JobKind.understand, parent=parent, params=PARAMS)
    flow.finish(cast(Session, db), only, JobStatus.skipped, error="it is not installed")
    assert (parent.status, parent.error) == (JobStatus.skipped, "it is not installed")


def test_a_tool_request_whose_operation_was_skipped_is_not_done(fake: FakeJobs, db: FakeDb) -> None:
    parent = fake.new(JobKind.pipeline, status=JobStatus.running)
    fetched = fake.new(JobKind.ingest, parent=parent)
    asked = fake.new(JobKind.analyze, parent=parent)
    flow.finish(cast(Session, db), fetched, JobStatus.succeeded)
    flow.finish(cast(Session, db), asked, JobStatus.skipped, error="it is paused")
    assert (parent.status, parent.error) == (JobStatus.skipped, "it is paused")


def test_work_that_broke_ends_the_wait_before_it(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It waited an hour, then the engine worked at it for five: it has not waited six."""
    _parent, job, _after = chain(fake)
    execute(job.id, busy())
    monkeypatch.setattr(flow, "now", lambda: START + timedelta(hours=6))
    execute(job.id, busy(60.0, counted=True))
    assert job.status == JobStatus.queued


def test_a_kind_that_cannot_wait_fails_and_does_not_stay_running(
    fake: FakeJobs, db: FakeDb
) -> None:
    job = fake.new(JobKind.features, celery_id="x")
    execute(job.id, busy())
    assert job.status == JobStatus.failed and "the engine is busy" in (job.error or "")


# --- a second message for the job ------------------------------------------------------------------


def test_a_job_whose_worker_died_is_taken_again(fake: FakeJobs, db: FakeDb) -> None:
    _parent, job, _after = chain(fake)
    mine = str(job.celery_id)
    job.status, job.deliveries = JobStatus.running, 1
    execute(job.id, lambda _ctx: None, mine)
    assert job.status == JobStatus.succeeded and job.deliveries == 2


@pytest.mark.parametrize("status", [JobStatus.running, JobStatus.cancelling])
def test_another_message_does_not_take_a_job_from_its_worker(
    fake: FakeJobs, db: FakeDb, status: JobStatus
) -> None:
    _parent, job, _after = chain(fake)
    job.status, job.deliveries = status, 1
    ran: list[Any] = []
    execute(job.id, ran.append, "an older message")
    assert ran == [] and (job.status, job.deliveries) == (status, 1)


def test_an_older_message_may_start_a_job_that_waits(fake: FakeJobs, db: FakeDb) -> None:
    """The worker died after it put the job back and before the new message was sent: the old one is all
    there is. When the new one was sent after all, it finds a worker at work."""
    _parent, job, _after = chain(fake)
    execute(job.id, busy(), str(job.celery_id))
    newer = str(job.celery_id)
    ran: list[Any] = []

    def works(ctx: Any) -> None:
        execute(job.id, ran.append, newer)
        ran.append(ctx.public_id)

    execute(job.id, works, "an older message")
    assert ran == [job.public_id] and job.status == JobStatus.succeeded


def test_a_worker_that_lost_the_job_says_nothing_about_its_end(fake: FakeJobs, db: FakeDb) -> None:
    _parent, job, _after = chain(fake)

    def reaped(ctx: Any) -> None:
        job.status, job.error = JobStatus.failed, "reaped"
        ctx.progress(0.5, force=True)

    execute(job.id, reaped)
    assert (job.status, job.error) == (JobStatus.failed, "reaped")


@pytest.mark.parametrize("status", sorted(set(JobStatus) - {JobStatus.running}))
def test_a_reaped_job_writes_nothing(fake: FakeJobs, db: FakeDb, status: JobStatus) -> None:
    """Any status but `running` ends the handler at its next progress: also `queued`, a job that another
    message will run."""
    _parent, job, _after = chain(fake)
    went_on: list[str] = []

    def loses_it(ctx: Any) -> None:
        job.status, job.progress = status, 0.25
        try:
            ctx.progress(0.5, force=True)
        finally:
            assert job.progress == 0.25
        went_on.append("wrote its results")

    execute(job.id, loses_it)
    assert went_on == []
    assert job.status == (JobStatus.cancelled if status == JobStatus.cancelling else status)


# --- the engine goes on with a job whose caller is gone ---------------------------------------------


@pytest.fixture
def with_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "engine_url", "http://ot-engine:8711")


def in_engine(db: FakeDb) -> list[str]:
    return list(db.info.get(flow._ENGINE, []))


@pytest.mark.usefixtures("with_engine")
@pytest.mark.parametrize("whole_chain", [True, False])
def test_a_cancel_reaches_the_engine_while_the_job_waits(
    fake: FakeJobs, db: FakeDb, whole_chain: bool
) -> None:
    parent, job, _after = chain(fake)
    execute(job.id, busy(60.0, counted=True))
    flow.cancel(cast(Session, db), parent if whole_chain else job)
    assert job.status == JobStatus.cancelled and in_engine(db) == [str(job.public_id)]


@pytest.mark.usefixtures("with_engine")
def test_a_deleted_recording_frees_the_engine(fake: FakeJobs, db: FakeDb) -> None:
    _parent, job, _after = chain(fake)
    execute(job.id, busy(60.0, counted=True))
    flow.end_before_delete(cast(Session, db), [job.id])
    assert in_engine(db) == [str(job.public_id)]


@pytest.mark.usefixtures("with_engine")
def test_a_job_that_gives_up_or_was_cancelled_unseen_frees_the_engine(
    fake: FakeJobs, db: FakeDb
) -> None:
    _parent, job, _after = chain(fake)
    execute(job.id, busy(60.0, counted=True))
    execute(job.id, busy(60.0, counted=True))
    assert job.status == JobStatus.failed and in_engine(db) == [str(job.public_id)]
    db.info.clear()
    _parent, dead, _after = chain(fake)
    dead.status, dead.deliveries = JobStatus.cancelling, 1  # its worker died before it saw that
    execute(dead.id, lambda _ctx: None)
    assert dead.status == JobStatus.cancelled and in_engine(db) == [str(dead.public_id)]


@pytest.mark.usefixtures("with_engine")
def test_the_engine_is_not_asked_about_jobs_it_never_had(fake: FakeJobs, db: FakeDb) -> None:
    parent, job, _after = chain(fake)
    flow.cancel(cast(Session, db), parent)
    assert job.status == JobStatus.cancelled and in_engine(db) == []
    _parent, done, _after = chain(fake)
    execute(done.id, lambda _ctx: None)
    assert done.status == JobStatus.succeeded and in_engine(db) == []


@pytest.mark.parametrize(("asked", "waits"), [(0.0, 1.0), (7.0, 7.0), (86400.0, 300.0)])
def test_the_wait_has_bounds(fake: FakeJobs, db: FakeDb, asked: float, waits: float) -> None:
    _parent, job, _after = chain(fake)
    execute(job.id, busy(asked))
    assert db.sent()[0][4] == waits
