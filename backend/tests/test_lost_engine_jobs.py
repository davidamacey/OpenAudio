"""A job of the engine whose worker was killed is sent again within minutes, while the engine still keeps
what it finished. The workers themselves say which tasks they run; without their word nothing is sent."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from app.core import celery as celery_module
from app.core.celery import ENGINE_QUEUE, LOST_LOOK_EVERY_S, WORKER_ANSWER_S, celery_app
from app.db.enums import JobKind, JobStatus
from app.db.models import Job
from app.jobs import claims
from app.workers import tasks
from tests.job_fakes import FakeDb, FakeJobs, scope

# How long the engine keeps the result of a job that nobody collected.
ENGINE_KEEPS_S = 600


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    return FakeJobs().install(monkeypatch)


@pytest.fixture
def db(fake: FakeJobs, monkeypatch: pytest.MonkeyPatch) -> FakeDb:
    found = FakeDb(fake)
    monkeypatch.setattr(tasks, "session_scope", lambda: scope(found))
    return found


def running(fake: FakeJobs, task_id: str, kind: JobKind = JobKind.understand) -> Job:
    params = {"steps": ["events"]} if kind == JobKind.understand else None
    job = fake.new(kind, status=JobStatus.running, celery_id=task_id, params=params)
    job.started_at = datetime.now(UTC)
    job.deliveries = 1
    return job


def workers_say(
    monkeypatch: pytest.MonkeyPatch,
    active: dict[str, list[str]] | None,
    *,
    queues: dict[str, str] | None = None,
    meanwhile: Callable[[], None] = lambda: None,
) -> None:
    """`active`: the tasks each worker that answers runs; `queues`: the queue each consumes."""

    class Inspect:
        def __init__(self, destination: list[str] | None = None, timeout: float = 0) -> None:
            self.names = destination

        def active_queues(self) -> dict[str, Any]:
            of = queues or {"engine@a": ENGINE_QUEUE, "cpu@a": "cpu"}
            return {name: [{"name": queue}] for name, queue in of.items()}

        def active(self) -> dict[str, Any] | None:
            meanwhile()
            if active is None:
                return None
            return {
                name: [{"id": task} for task in ids]
                for name, ids in active.items()
                if self.names is None or name in self.names
            }

    monkeypatch.setattr(celery_module.celery_app.control, "inspect", Inspect)


def test_a_job_no_worker_runs_is_sent_again(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    lost, alive = running(fake, "killed"), running(fake, "at work")
    workers_say(monkeypatch, {"engine@a": ["at work"]})
    assert tasks.resend_lost_engine_jobs.run() == 1
    assert lost.status == JobStatus.queued and lost.celery_id not in (None, "killed")
    assert lost.deliveries == 1, "the kill was a try: a file that kills every worker must end"
    assert alive.status == JobStatus.running and alive.celery_id == "at work"
    assert [message[0] for message in db.sent()] == ["openaudio.understand"]


@pytest.mark.parametrize(
    ("active", "queues"),
    [
        (None, None),
        ({}, None),
        ({"cpu@a": []}, None),
        ({"cpu@a": []}, {"cpu@a": "cpu"}),
        # One of two did not answer the second question: the job may be there.
        ({"engine@a": []}, {"engine@a": ENGINE_QUEUE, "engine@b": ENGINE_QUEUE}),
    ],
)
def test_without_the_word_of_the_engines_workers_nothing_is_sent(
    fake: FakeJobs,
    db: FakeDb,
    monkeypatch: pytest.MonkeyPatch,
    active: dict[str, list[str]] | None,
    queues: dict[str, str] | None,
) -> None:
    job = running(fake, "t1")
    workers_say(monkeypatch, active, queues=queues)
    assert tasks.resend_lost_engine_jobs.run() == 0
    assert job.status == JobStatus.running and db.sent() == []


def test_a_broker_that_is_down_proves_nothing(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(**_: object) -> object:
        raise claims.BrokerError("the broker is down")

    job = running(fake, "t1")
    monkeypatch.setattr(celery_app.control, "inspect", broken)
    assert tasks.resend_lost_engine_jobs.run() == 0 and job.status == JobStatus.running


@pytest.mark.parametrize(
    ("status", "task_id"), [(JobStatus.succeeded, "t1"), (JobStatus.running, "t2")]
)
def test_a_job_that_moved_on_during_the_question_is_left_alone(
    fake: FakeJobs,
    db: FakeDb,
    monkeypatch: pytest.MonkeyPatch,
    status: JobStatus,
    task_id: str,
) -> None:
    job = running(fake, "t1")

    def moves_on() -> None:
        job.status, job.celery_id = status, task_id

    workers_say(monkeypatch, {"engine@a": []}, meanwhile=moves_on)
    assert tasks.resend_lost_engine_jobs.run() == 0
    assert (job.status, job.celery_id) == (status, task_id) and db.sent() == []


def test_other_kinds_are_the_reapers(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The GPU worker cannot answer while a model runs, so its silence says nothing."""
    job = running(fake, "t1", JobKind.diarization)
    workers_say(monkeypatch, {"engine@a": []})
    assert tasks.resend_lost_engine_jobs.run() == 0 and job.status == JobStatus.running


def test_two_looks_fit_into_what_the_engine_keeps() -> None:
    """The first may come while the worker is only starting again."""
    entry = celery_app.conf.beat_schedule["resend-lost-engine-jobs"]
    assert entry["task"] == tasks.resend_lost_engine_jobs.name
    assert entry["schedule"] == LOST_LOOK_EVERY_S == entry["options"]["expires"]
    assert 2 * (LOST_LOOK_EVERY_S + 2 * WORKER_ANSWER_S) < ENGINE_KEEPS_S / 2
