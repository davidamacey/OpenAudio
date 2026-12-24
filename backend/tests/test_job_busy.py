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
from app.workers.context import JobBusy, execute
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
    _parent, job, _after = chain(fake)
    seen: list[bool] = []

    def handler(ctx: Any) -> None:
        seen.append(ctx.last_try)
        busy(60.0, counted=True)(ctx)

    execute(job.id, handler)
    assert job.deliveries == 1 and job.status == JobStatus.queued
    execute(job.id, handler)
    assert seen == [False, True]


@pytest.mark.parametrize(("asked", "waits"), [(0.0, 1.0), (7.0, 7.0), (86400.0, 300.0)])
def test_the_wait_has_bounds(fake: FakeJobs, db: FakeDb, asked: float, waits: float) -> None:
    _parent, job, _after = chain(fake)
    execute(job.id, busy(asked))
    assert db.sent()[0][4] == waits
