"""A queued job is lost only when its queue is not being worked (review item 8): every claim
records when a worker last took a job from its queue, and the reaper fails a queued job only when
that queue has had no claim for the whole grace. Fake clock and fake Redis; no service."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
from sqlalchemy.orm import Session

from app.core import redis_client
from app.core.config import get_settings
from app.db.enums import JobKind, JobStatus
from app.jobs import claims, flow
from app.workers import context, tasks
from tests.job_fakes import FakeDb, FakeJobs, FakeRedis, scope

GRACE = timedelta(hours=12)
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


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
    idle = claims.idle_queues(["cpu", "gpu", "query"], GRACE, clock=lambda: _at(NOW))
    assert idle == {"cpu", "query"}, "cpu was last claimed 13 h ago and query never"


def test_unreadable_claims_are_none_not_all_idle(redis: FakeRedis) -> None:
    redis.down = True
    assert claims.idle_queues(["cpu", "gpu"], GRACE, clock=lambda: _at(NOW)) is None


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


def test_the_reaper_task_reaps_nothing_when_redis_cannot_be_read(
    redis: FakeRedis, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    redis.down = True
    ran: list[object] = []
    monkeypatch.setattr(flow, "reap_stale", lambda *_a, **k: ran.append(k) or 5)
    with caplog.at_level(logging.WARNING):
        assert tasks.reap_stale_jobs.run() == 0
    assert ran == [] and "Redis" in caplog.text


def test_the_reaper_task_passes_the_idle_queues(
    redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    claims.record("gpu")
    seen: list[set[str]] = []

    class Scope:
        def __enter__(self) -> object:
            return object()

        def __exit__(self, *_: object) -> None:
            return None

    monkeypatch.setattr(tasks, "session_scope", Scope)
    monkeypatch.setattr(flow, "reap_stale", lambda *_a, **k: seen.append(k["idle_queues"]) or 0)
    tasks.reap_stale_jobs.run()
    assert seen == [{"cpu"}]


def test_claiming_a_job_records_its_queue(
    fake: FakeJobs, redis: FakeRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = FakeDb(fake)
    job = fake.new(JobKind.diarization, recording_id=None, celery_id="sent")
    monkeypatch.setattr(context, "session_scope", lambda: scope(db))
    assert context._claim(job.id, get_settings()) is not None
    assert claims.idle_queues(["cpu", "gpu"], GRACE) == {"cpu"}
