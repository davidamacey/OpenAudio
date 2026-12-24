"""A queued job is lost only when its queue is not being worked (review item 8): every claim
records when a worker last took a job from its queue, and the reaper fails a queued job only when a
worker consumes that queue and it has had no claim for the whole grace. A queue no worker consumes
waits; a missing claim starts the grace; a Redis or broker that cannot be read reaps nothing. Fake
clock, fake Redis and fake inspection; no service."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from kombu.exceptions import OperationalError as KombuOperationalError
from sqlalchemy.orm import Session

from app.core import redis_client
from app.core.celery import celery_app
from app.core.config import get_settings
from app.db.enums import JobKind, JobStatus
from app.db.models import Job
from app.jobs import claims, flow
from app.workers import context, tasks
from tests.job_fakes import FakeDb, FakeJobs, FakeRedis, scope

GRACE = timedelta(hours=12)
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
ALL = frozenset({"cpu", "gpu", "query"})


@pytest.fixture
def redis(monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda *_a: fake)
    return fake


def _at(moment: datetime) -> float:
    return moment.timestamp()


def test_a_queue_claimed_within_the_grace_is_being_worked(redis: FakeRedis) -> None:
    claims.record("gpu", clock=lambda: _at(NOW - timedelta(hours=1)))
    claims.record("cpu", clock=lambda: _at(NOW - timedelta(hours=13)))
    claims.record("query", clock=lambda: _at(NOW - timedelta(hours=13)))
    idle = claims.idle_queues(["cpu", "gpu", "query"], GRACE, ALL, clock=lambda: _at(NOW))
    assert idle == {"cpu", "query"}, "cpu and query were last claimed 13 h ago, gpu 1 h ago"


def test_a_queue_never_claimed_is_seeded_not_idle(redis: FakeRedis) -> None:
    """The first run after an upgrade finds no claims at all: a busy queue's old jobs must not be
    reaped for that. A missing claim is set to now and the grace starts from it."""
    first = claims.idle_queues(["cpu", "gpu"], GRACE, ALL, clock=lambda: _at(NOW))
    assert first == set()
    assert redis.values[claims._key("gpu")] == repr(_at(NOW))
    later = NOW + GRACE + timedelta(minutes=1)
    assert claims.idle_queues(["cpu", "gpu"], GRACE, ALL, clock=lambda: _at(later)) == {
        "cpu",
        "gpu",
    }


def test_seeding_never_overwrites_a_claim_made_meanwhile(
    redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    redis.values[claims._key("gpu")] = repr(_at(NOW - timedelta(hours=13)))
    # The read saw no claim; a worker recorded one before the seed was written.
    monkeypatch.setattr(redis, "mget", lambda keys: [None for _ in keys])
    claims.idle_queues(["gpu"], GRACE, ALL, clock=lambda: _at(NOW))
    assert redis.values[claims._key("gpu")] == repr(_at(NOW - timedelta(hours=13)))


def test_a_queue_no_worker_consumes_is_never_idle(redis: FakeRedis) -> None:
    """No GPU worker (scaled to 0, or a solo worker busy with a model and not answering): GPU jobs
    wait. When a worker comes back it gets the whole grace before its queue can count as idle."""
    claims.record("gpu", clock=lambda: _at(NOW - timedelta(days=2)))
    assert claims.idle_queues(["gpu"], GRACE, {"cpu"}, clock=lambda: _at(NOW)) == set()
    back = NOW + timedelta(minutes=5)
    assert claims.idle_queues(["gpu"], GRACE, {"gpu"}, clock=lambda: _at(back)) == set()
    late = NOW + GRACE + timedelta(minutes=1)
    assert claims.idle_queues(["gpu"], GRACE, {"gpu"}, clock=lambda: _at(late)) == {"gpu"}


def test_consumed_queues_come_from_the_workers(monkeypatch: pytest.MonkeyPatch) -> None:
    replies: list[dict[str, list[dict[str, str]]] | None] = [
        {"cpu@a": [{"name": "cpu"}], "gpu@b": [{"name": "gpu"}]},
        None,  # no worker answered in time
    ]
    timeouts: list[float] = []

    class Inspect:
        def active_queues(self) -> dict[str, list[dict[str, str]]] | None:
            return replies.pop(0)

    def inspect(*, timeout: float) -> Inspect:
        timeouts.append(timeout)
        return Inspect()

    monkeypatch.setattr(celery_app.control, "inspect", inspect)
    assert claims.consumed_queues() == {"cpu", "gpu"}
    assert claims.consumed_queues() == set()
    assert timeouts == [claims.INSPECT_TIMEOUT_S] * 2


def test_unreadable_claims_are_none_not_all_idle(redis: FakeRedis) -> None:
    redis.down = True
    assert claims.idle_queues(["cpu", "gpu"], GRACE, ALL, clock=lambda: _at(NOW)) is None


def test_a_claim_that_cannot_be_written_does_not_stop_the_job(
    redis: FakeRedis, caplog: pytest.LogCaptureFixture
) -> None:
    redis.down = True
    with caplog.at_level(logging.WARNING):
        claims.record("gpu")
    assert "gpu" in caplog.text


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    return FakeJobs().install(monkeypatch)


def _waiting(fake: FakeJobs, kind: JobKind) -> int:
    job = fake.new(kind, recording_id=1, celery_id="sent")
    job.updated_at = NOW - timedelta(days=2)
    fake.stale_rows.append(job.id)
    return job.id


def _reap(db: FakeDb, idle: set[str]) -> int:
    return flow.reap_stale(
        cast(Session, db), queued_for=GRACE, running_for=timedelta(hours=7), idle_queues=idle
    )


def test_a_step_waiting_behind_a_busy_gpu_queue_is_not_reaped(fake: FakeJobs) -> None:
    db = FakeDb(fake)
    gpu_job, cpu_job = _waiting(fake, JobKind.diarization), _waiting(fake, JobKind.enhance)
    assert _reap(db, {"cpu"}) == 1
    assert fake.rows[gpu_job].status == JobStatus.queued
    assert fake.rows[cpu_job].status == JobStatus.failed


def test_a_lost_fan_out_counts_against_the_cpu_queue(fake: FakeJobs) -> None:
    db = FakeDb(fake)
    batch = _waiting(fake, JobKind.batch)
    assert _reap(db, {"gpu"}) == 0 and fake.rows[batch].status == JobStatus.queued
    assert _reap(db, {"cpu"}) == 1 and fake.rows[batch].status == JobStatus.failed


def _worker_died(fake: FakeJobs, kind: JobKind, status: JobStatus = JobStatus.running) -> Job:
    params = {"steps": ["events"]} if kind == JobKind.understand else None
    job = fake.new(kind, status=status, celery_id="dead", params=params)
    job.started_at = NOW - timedelta(hours=8)
    job.deliveries = 1
    fake.stale_rows.append(job.id)
    return job


def test_a_job_of_the_engine_whose_worker_died_is_sent_again(fake: FakeJobs) -> None:
    """The engine may still work at it. The broker's second message for the dead try is another task."""
    db = FakeDb(fake)
    job = _worker_died(fake, JobKind.understand)
    assert _reap(db, set()) == 0
    assert job.status == JobStatus.queued and job.error is None and job.deliveries == 1
    assert job.celery_id not in (None, "dead")
    assert [message[0] for message in db.sent()] == ["openaudio.understand"]


@pytest.mark.parametrize(
    ("kind", "status"),
    [(JobKind.diarization, JobStatus.running), (JobKind.understand, JobStatus.cancelling)],
)
def test_any_other_job_whose_worker_died_fails(
    fake: FakeJobs, kind: JobKind, status: JobStatus
) -> None:
    db = FakeDb(fake)
    job = _worker_died(fake, kind, status)
    assert _reap(db, set()) == 1 and job.status == JobStatus.failed


class _Scope:
    def __enter__(self) -> object:
        return object()

    def __exit__(self, *_: object) -> None:
        return None


def test_the_reaper_task_reaps_nothing_when_redis_cannot_be_read(
    redis: FakeRedis, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    redis.down = True
    ran: list[object] = []
    monkeypatch.setattr(claims, "consumed_queues", lambda: set(ALL))
    monkeypatch.setattr(flow, "reap_stale", lambda *_a, **k: ran.append(k) or 5)
    with caplog.at_level(logging.WARNING):
        assert tasks.reap_stale_jobs.run() == 0
    assert ran == [] and "Redis" in caplog.text


def test_the_reaper_task_reaps_nothing_when_the_workers_cannot_be_asked(
    redis: FakeRedis, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(**_: object) -> object:
        raise KombuOperationalError("the broker is down")

    ran: list[object] = []
    monkeypatch.setattr(celery_app.control, "inspect", broken)
    monkeypatch.setattr(flow, "reap_stale", lambda *_a, **k: ran.append(k) or 5)
    with caplog.at_level(logging.WARNING):
        assert tasks.reap_stale_jobs.run() == 0
    assert ran == [] and "workers" in caplog.text


def test_the_reaper_task_passes_the_idle_queues(
    redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    old = repr(_at(datetime.now(UTC) - timedelta(days=2)))
    redis.values.update({claims._key(q): old for q in ("cpu", "gpu", "query")})
    claims.record("gpu")
    seen: list[set[str]] = []
    monkeypatch.setattr(claims, "consumed_queues", lambda: {"cpu", "gpu"})
    monkeypatch.setattr(tasks, "session_scope", _Scope)
    monkeypatch.setattr(flow, "reap_stale", lambda *_a, **k: seen.append(k["idle_queues"]) or 0)
    tasks.reap_stale_jobs.run()
    assert seen == [{"cpu"}], "gpu was just claimed and no worker consumes query"


def test_claiming_a_job_records_its_queue(
    fake: FakeJobs, redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = FakeDb(fake)
    job = fake.new(JobKind.diarization, recording_id=None, celery_id="sent")
    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    assert context._claim(job.id, get_settings()) is not None
    assert set(redis.values) == {claims._key("gpu")}
