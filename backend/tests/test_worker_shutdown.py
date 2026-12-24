"""A worker that is told to stop while its job waits for the engine: the job goes back to its queue at once,
is no failed try, and the engine goes on with it."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from celery.exceptions import Reject
from celery.signals import worker_shutting_down
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core import celery as core_celery
from app.core.config import get_settings
from app.db.enums import JobKind, JobStatus
from app.db.models import Job
from app.jobs import claims, flow
from app.workers import context
from app.workers.context import JobLost, WorkerStopping, execute
from tests.job_fakes import FakeDb, FakeJobs, scope
from tests.stopping_worker import MESSAGE

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    return FakeJobs().install(monkeypatch)


@pytest.fixture
def db(fake: FakeJobs, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeDb:
    db = FakeDb(fake)
    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    monkeypatch.setattr(get_settings(), "scratch_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "engine_url", "http://ot-engine:8711")
    monkeypatch.setattr(claims, "record", lambda _queue: None)
    return db


@pytest.fixture
def stopping(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(context, "worker_stopping", lambda: True)


def new_job(fake: FakeJobs, kind: JobKind = JobKind.understand) -> Job:
    params = {"steps": ["events"]} if kind == JobKind.understand else {}
    return fake.new(kind, celery_id=MESSAGE, params=params)


def waits(ctx: Any) -> None:
    ctx.progress(0.5)


def test_celerys_signal_says_that_the_worker_stops() -> None:
    assert not core_celery.worker_stopping()
    try:
        worker_shutting_down.send(sender="engine@x", sig="SIGTERM", how="Warm", exitcode=0)
        assert core_celery.worker_stopping()
    finally:
        core_celery._stopping.clear()


@pytest.mark.usefixtures("stopping")
def test_the_job_is_given_back_and_the_next_worker_takes_it(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = new_job(fake)
    for _ in range(5):  # more often than the limit on deliveries
        with pytest.raises(Reject) as given_back:
            execute(job.id, waits, MESSAGE)
        assert given_back.value.requeue is True
        assert (job.status, job.deliveries, job.celery_id) == (JobStatus.queued, 0, MESSAGE)
        assert job.started_at is None
    assert db.sent() == [], "the broker has the message: a second one would run it twice"
    assert db.info.get(flow._ENGINE) is None, "the engine goes on"
    monkeypatch.setattr(context, "worker_stopping", lambda: False)
    execute(job.id, waits, MESSAGE)
    assert job.status == JobStatus.succeeded


@pytest.mark.usefixtures("stopping")
def test_a_cancel_before_the_next_try_reaches_the_engine(fake: FakeJobs, db: FakeDb) -> None:
    job = new_job(fake)
    with pytest.raises(Reject):
        execute(job.id, waits, MESSAGE)
    flow.cancel(cast(Session, db), job)
    assert db.info[flow._ENGINE] == [str(job.public_id)]
    assert db.info[flow._REVOKE] == [MESSAGE]


@pytest.mark.usefixtures("stopping")
@pytest.mark.parametrize(
    ("meanwhile", "after"),
    [
        (JobStatus.cancelling, JobStatus.cancelled),
        (JobStatus.failed, JobStatus.failed),
    ],
)
def test_a_job_that_was_stopped_meanwhile_is_not_given_back(
    fake: FakeJobs, db: FakeDb, meanwhile: JobStatus, after: JobStatus
) -> None:
    job = new_job(fake)

    def stopped(ctx: Any) -> None:
        job.status = meanwhile
        ctx.progress(0.5)

    execute(job.id, stopped, MESSAGE)
    assert job.status == after


@pytest.mark.usefixtures("stopping")
def test_a_job_that_another_message_has_is_left_to_it(fake: FakeJobs, db: FakeDb) -> None:
    job = new_job(fake)

    def taken(ctx: Any) -> None:
        job.celery_id = "another message"
        ctx.progress(0.5)

    execute(job.id, taken, MESSAGE)
    assert (job.status, job.deliveries) == (JobStatus.running, 1)


@pytest.mark.usefixtures("stopping")
def test_without_the_database_the_message_still_goes_back(
    fake: FakeJobs, db: FakeDb, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = new_job(fake)

    def database_goes(ctx: Any) -> None:
        def down() -> Any:
            raise OperationalError("SELECT 1", {}, Exception("the server closed the connection"))

        monkeypatch.setattr(context, "session_scope", down)
        ctx.progress(0.5)

    with pytest.raises(Reject):
        execute(job.id, database_goes, MESSAGE)


@pytest.mark.usefixtures("stopping")
def test_results_that_are_there_are_written(fake: FakeJobs, db: FakeDb) -> None:
    """The engine has answered (`force`): saving takes moments, and it keeps its answer only minutes."""
    job = new_job(fake)
    execute(job.id, lambda ctx: ctx.progress(0.95, force=True), MESSAGE)
    assert job.status == JobStatus.succeeded


@pytest.mark.usefixtures("stopping")
def test_a_job_that_works_here_is_finished(fake: FakeJobs, db: FakeDb) -> None:
    job = new_job(fake, JobKind.features)
    execute(job.id, waits, MESSAGE)
    assert job.status == JobStatus.succeeded


def test_only_a_job_that_was_given_up_is_cancelled_in_the_engine() -> None:
    from app.engine.leave import KeepsRunning

    assert issubclass(JobLost, KeepsRunning) and issubclass(WorkerStopping, KeepsRunning)
    assert not issubclass(context.JobCancelled, KeepsRunning)


# --- a real worker, a real signal ------------------------------------------------------------------


@pytest.fixture
def worker(tmp_path: Path) -> Iterator[subprocess.Popen[str]]:
    with (tmp_path / "worker.log").open("w") as log:
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", "tests.stopping_worker", str(tmp_path)],
            cwd=BACKEND,
            stdout=subprocess.PIPE,
            stderr=log,
            text=True,
        )
    with process:
        yield process
        process.kill()  # nothing when it has ended


def test_sigterm_ends_a_waiting_worker_and_its_message_is_in_the_queue(
    worker: subprocess.Popen[str], tmp_path: Path
) -> None:
    log, queue = tmp_path / "worker.log", tmp_path / "queue"
    assert worker.stdout is not None
    # Celery's own banner comes first.
    assert any(line == "at work\n" for line in worker.stdout), log.read_text()
    assert list(queue.iterdir()) == [], "the worker has the message"
    worker.terminate()
    # Without the hand-back it waits for its job, for hours.
    out, _ = worker.communicate(timeout=60)
    assert worker.returncode == 0, log.read_text()
    assert out.splitlines()[-1] == f"row queued 0 {MESSAGE}"
    [message] = [json.loads(p.read_text()) for p in queue.iterdir()]
    assert message["headers"]["id"] == MESSAGE
    assert json.loads(base64.b64decode(message["body"]))[1] == {"job_id": 1}
