"""Bulk delete without a database: the bound, one transaction, files removed after the commit."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DataError, OperationalError

from app.api.app import create_app
from app.core.celery import celery_app
from app.core.config import Settings, get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind, JobStatus, RecordingStatus
from app.jobs import flow
from app.services import identities, recordings
from tests.job_fakes import FakeDb, FakeJobs


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings.model_validate(
        {"postgres_password": "p1", "redis_password": "r1", "model_store_dir": "/nonexistent"}
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("path", ["/api/v1/recordings", "/api/v1/identities"])
@pytest.mark.parametrize("count", [0, 501])
def test_bulk_delete_is_bounded(client: TestClient, path: str, count: int) -> None:
    ids = [str(uuid.uuid4()) for _ in range(count)]
    resp = client.post(f"{path}/bulk-delete", json={"ids": ids})
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"


class Log:
    """A session and a store that write down what was asked of them, in order."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def commit(self) -> None:
        self.calls.append("commit")

    def rollback(self) -> None:
        self.calls.append("rollback")

    def delete(self, row: object) -> None:
        self.calls.append("delete")

    def delete_prefix(self, prefix: str) -> None:
        self.calls.append(f"files {prefix}")


def test_each_family_goes_in_its_own_transaction_and_files_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two named originals, each with a version: two transactions, each family's files removed
    after its own commit; a version named beside its original is not deleted twice."""
    parents = [SimpleNamespace(id=n, public_id=uuid.uuid4()) for n in (1, 2)]
    kids = [SimpleNamespace(id=n, public_id=uuid.uuid4()) for n in (3, 4)]
    tree = {p.public_id: [p, k] for p, k in zip(parents, kids, strict=True)}
    log = Log()

    def families(_db: Any, ids: list[uuid.UUID], **_kw: Any) -> list[Any]:
        return [r for i in ids for r in tree.get(i, [])]

    monkeypatch.setattr(recordings.repo, "families", families)
    monkeypatch.setattr(recordings.repo, "delete_by_ids", lambda _db, _ids: log.calls.append("sql"))
    monkeypatch.setattr(recordings.jobs_repo, "open_ids_for_recordings", lambda _db, _ids: [])
    monkeypatch.setattr(recordings.jobs_repo, "ids_for_recordings", lambda _db, _ids: [])
    monkeypatch.setattr(recordings.jobs_repo, "outputs_of", lambda _db, _ids: {})
    asked = [parents[0].public_id, kids[0].public_id, parents[1].public_id, uuid.uuid4()]
    done = recordings.delete_recordings(cast(Any, log), cast(Any, log), asked)
    assert (done.deleted, done.busy) == (3, 0)
    steps = [c.split()[0] for c in log.calls]
    assert steps == ["sql", "commit", "files", "files"] * 2 + ["sql", "commit"]


def test_a_busy_family_is_left_and_counted_and_the_rest_go(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [SimpleNamespace(id=n, public_id=uuid.uuid4()) for n in (1, 2)]
    log = Log()
    busy = rows[0].public_id

    def delete(_db: Any, _store: Any, ids: list[uuid.UUID]) -> list[Any]:
        if ids == [busy]:
            raise Conflict("new work keeps starting on these recordings; try again shortly")
        return [r for r in rows if r.public_id in ids], []

    monkeypatch.setattr(recordings, "_delete_families", delete)
    done = recordings.delete_recordings(cast(Any, log), cast(Any, log), [r.public_id for r in rows])
    assert (done.deleted, done.busy) == (1, 1) and log.calls == ["rollback"]


@pytest.mark.parametrize(
    ("error", "counts"),
    [
        (OperationalError("SELECT", {}, Exception("deadlock detected")), (1, 1, 0)),
        (OperationalError("SELECT", {}, Exception("lock timeout")), (1, 1, 0)),
        (DataError("DELETE", {}, Exception("invalid input")), (1, 0, 1)),
    ],
)
def test_a_family_the_database_refuses_is_rolled_back_counted_and_the_rest_go(
    monkeypatch: pytest.MonkeyPatch, error: Exception, counts: tuple[int, int, int]
) -> None:
    """A deadlock or lock timeout is busy (try again); any other database error failed that family
    only. Either way it is rolled back and the next family is tried."""
    rows = [SimpleNamespace(id=n, public_id=uuid.uuid4()) for n in (1, 2)]
    log = Log()

    def delete(_db: Any, _store: Any, ids: list[uuid.UUID]) -> Any:
        if ids == [rows[0].public_id]:
            raise error
        return [r for r in rows if r.public_id in ids], []

    monkeypatch.setattr(recordings, "_delete_families", delete)
    done = recordings.delete_recordings(cast(Any, log), cast(Any, log), [r.public_id for r in rows])
    assert (done.deleted, done.busy, done.failed) == counts and log.calls == ["rollback"]


def test_files_that_cannot_be_removed_after_the_commit_do_not_stop_the_task(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """The rows are gone once committed; a file that cannot be removed is logged with its key
    (no sweep removes such files) and counted, and the next family still goes."""
    rows = [SimpleNamespace(id=n, public_id=uuid.uuid4()) for n in (1, 2)]
    log = Log()

    class Store(Log):
        def delete_prefix(self, prefix: str) -> None:
            if str(rows[0].public_id) in prefix:
                raise PermissionError(13, "Permission denied")
            super().delete_prefix(prefix)

    monkeypatch.setattr(
        recordings.repo, "families", lambda _db, ids, **_kw: [r for r in rows if r.public_id in ids]
    )
    monkeypatch.setattr(recordings.repo, "delete_by_ids", lambda _db, _ids: log.calls.append("sql"))
    monkeypatch.setattr(recordings.jobs_repo, "open_ids_for_recordings", lambda _db, _ids: [])
    monkeypatch.setattr(recordings.jobs_repo, "ids_for_recordings", lambda _db, _ids: [])
    monkeypatch.setattr(recordings.jobs_repo, "outputs_of", lambda _db, _ids: {})
    store = Store()
    with caplog.at_level(logging.WARNING):
        done = recordings.delete_recordings(
            cast(Any, log), cast(Any, store), [r.public_id for r in rows]
        )
    assert (done.deleted, done.busy, done.failed, done.files_left) == (2, 0, 0, 1)
    assert store.calls == [f"files {recordings.recording_prefix(rows[1].public_id)}"]
    assert recordings.recording_prefix(rows[0].public_id) in caplog.text


def test_people_go_in_one_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [object(), object()]
    log = Log()
    monkeypatch.setattr(identities.repo, "identities_by_public_ids", lambda _db, _ids: rows)
    ids = [uuid.uuid4(), uuid.uuid4()]
    assert identities.delete_identities(cast(Any, log), ids) == 2
    assert log.calls == ["delete", "delete", "commit"]


# --- review item 1: deleting recordings never strands a batch ---------------------------------


def _deleting(monkeypatch: pytest.MonkeyPatch, fake: FakeJobs, family: list[Any]) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(recordings.repo, "families", lambda _db, _ids, **_kw: family)
    monkeypatch.setattr(recordings.repo, "delete_by_ids", lambda _db, _ids: calls.append("sql"))
    monkeypatch.setattr(recordings.jobs_repo, "ids_for_recordings", lambda _db, _ids: [])
    monkeypatch.setattr(recordings.jobs_repo, "outputs_of", lambda _db, _ids: {})
    return calls


def test_deleting_a_batchs_active_recordings_starts_its_next_wave(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeJobs().install(monkeypatch)
    monkeypatch.setattr(flow, "get_settings", lambda: SimpleNamespace(batch_wave_size=2))
    db = FakeDb(fake)
    batch = fake.new(JobKind.batch, status=JobStatus.running)
    recs = [fake.recording(RecordingStatus.ready) for _ in range(4)]
    kids = [
        fake.new(JobKind.enhance, parent=batch, recording_id=r.id, celery_id="c" if i < 2 else None)
        for i, r in enumerate(recs)
    ]
    kids[0].status = JobStatus.running
    calls = _deleting(monkeypatch, fake, recs[:2])
    assert recordings.delete_recordings(cast(Any, db), Log(), [recs[0].public_id]).deleted == 1
    assert [k.status for k in kids[:2]] == [JobStatus.cancelled, JobStatus.cancelled]
    assert [name for name, *_ in db.sent()] == ["openaudio.enhance"] * 2, "the next wave starts"
    assert batch.status == JobStatus.running and calls == ["sql"]
    assert fake.locks.index(batch.id) < fake.locks.index(kids[0].id)


def test_deleting_the_last_recordings_of_a_batch_finishes_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeJobs().install(monkeypatch)
    db = FakeDb(fake)
    batch = fake.new(JobKind.batch, status=JobStatus.running)
    rec = fake.recording(RecordingStatus.ready)
    chain = fake.new(JobKind.analyze, status=JobStatus.running, parent=batch, recording_id=rec.id)
    step = fake.new(JobKind.vad, status=JobStatus.running, parent=chain, recording_id=rec.id)
    _deleting(monkeypatch, fake, [rec])
    recordings.delete_recordings(cast(Any, db), Log(), [rec.public_id])
    assert step.status == chain.status == JobStatus.cancelled
    assert batch.status == JobStatus.failed and "the recording was deleted" in (batch.error or "")


def _two_ingests(fake: FakeJobs) -> tuple[Any, list[Any]]:
    """Recording X with two ingest jobs, one queued and one running (a retry and a re-upload)."""
    rec = fake.recording(RecordingStatus.ingesting)
    jobs = [
        fake.new(JobKind.ingest, recording_id=rec.id, celery_id="a"),
        fake.new(JobKind.ingest, status=JobStatus.running, recording_id=rec.id, celery_id="b"),
    ]
    return rec, jobs


def test_a_delete_fails_no_ingest_of_the_recordings_it_deletes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Failing the ingest UPDATEs the recording; inside the delete that locks a recording before
    the next job (a deadlock with that job's worker), and the row is deleted anyway."""
    fake = FakeJobs().install(monkeypatch)
    db = FakeDb(fake)
    rec, jobs = _two_ingests(fake)
    chain = fake.new(JobKind.analyze, status=JobStatus.running, recording_id=rec.id)
    fake.new(JobKind.url_import, status=JobStatus.running, parent=chain, recording_id=rec.id)
    failed: list[list[int]] = []
    monkeypatch.setattr(
        flow, "_fail_ingests", lambda _db, js, *_a: failed.append([j.id for j in js])
    )
    flow.end_before_delete(cast(Any, db), [jobs[0].id, jobs[1].id, chain.id])
    assert failed == []
    assert all(j.status == JobStatus.cancelled for j in fake.rows.values())
    assert rec.status == RecordingStatus.ingesting


def test_a_delete_locks_every_job_before_it_ends_any(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lock order: all the family's jobs (parents first, in id order), then anything else."""
    fake = FakeJobs().install(monkeypatch)
    db = FakeDb(fake)
    _rec, jobs = _two_ingests(fake)
    events: list[tuple[str, int]] = []
    lock, finish = fake.lock, flow.finish

    def locking(_db: Any, job_id: int, **kw: Any) -> Any:
        events.append(("lock", job_id))
        return lock(_db, job_id, **kw)

    def ending(_db: Any, job: Any, *a: Any, **kw: Any) -> None:
        events.append(("end", job.id))
        finish(_db, job, *a, **kw)

    monkeypatch.setattr(flow.jobs_repo, "lock", locking)
    monkeypatch.setattr(flow, "finish", ending)
    flow.end_before_delete(cast(Any, db), [jobs[1].id, jobs[0].id])
    first_end = events.index(("end", jobs[0].id))
    assert [e for e in events[:first_end] if e[0] == "lock"] == [
        ("lock", jobs[0].id),
        ("lock", jobs[1].id),
    ]
    assert all(kind == "end" for kind, _ in events[first_end:])


# --- review item 5: a bulk delete runs as a task the page polls --------------------------------


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **kw: calls.append((name, kw)))
    return calls


def test_the_request_queues_the_delete_and_deletes_nothing(
    client: TestClient, sent: list[tuple[str, dict[str, Any]]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(recordings, "_delete_families", lambda *_a: pytest.fail("deleted inline"))
    ids = [str(uuid.uuid4()) for _ in range(500)]
    resp = client.post("/api/v1/recordings/bulk-delete", json={"ids": ids})
    assert resp.status_code == 202
    body = resp.json()
    assert body["status"] == "pending" and body["count"] is None
    [(name, options)] = sent
    assert name == "openaudio.delete_recordings" and options["queue"] == "cpu"
    assert options["task_id"] == body["delete_id"] and options["kwargs"] == {"recording_ids": ids}
    # No expiry: a delete the page stopped waiting for still happens, as the page then says.
    assert options["expires"] is None and options["ignore_result"] is False


def test_a_delete_that_cannot_be_queued_is_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: object, **__: object) -> None:
        raise OSError("connection refused")

    monkeypatch.setattr(celery_app, "send_task", down)
    resp = client.post("/api/v1/recordings/bulk-delete", json={"ids": [str(uuid.uuid4())]})
    assert resp.status_code == 503 and resp.json()["code"] == "unavailable"


def _result(state: str, value: object = None) -> Any:
    return lambda _id: SimpleNamespace(state=state, result=value)


DONE = {"kind": "recordings_deleted", "deleted": 3, "busy": 0, "failed": 0, "files_left": 0}


@pytest.mark.parametrize(
    ("state", "value", "status", "count"),
    [
        ("PENDING", None, "pending", None),
        ("STARTED", None, "pending", None),
        ("SUCCESS", DONE, "done", 3),
        ("SUCCESS", {**DONE, "busy": 2}, "done", 3),
        ("SUCCESS", {**DONE, "failed": 1}, "done", 3),
        ("SUCCESS", {**DONE, "files_left": 1}, "done", 3),
        ("FAILURE", OSError("/data/media/secret"), "failed", None),
        ("REVOKED", None, "failed", None),
    ],
)
def test_the_status_of_a_bulk_delete(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
    value: object,
    status: str,
    count: int | None,
) -> None:
    monkeypatch.setattr(celery_app, "AsyncResult", _result(state, value))
    body = client.get(f"/api/v1/recordings/bulk-delete/{uuid.uuid4()}").json()
    assert (body["status"], body["count"]) == (status, count)
    noted = isinstance(value, dict) and any(value[k] for k in ("busy", "failed", "files_left"))
    assert (body["error"] is None) == (status != "failed" and not noted)
    assert "/data" not in (body["error"] or "")


@pytest.mark.parametrize("value", [{"recording_id": "x", "ok": True}, [0.1, 0.2]])
def test_another_tasks_result_is_not_a_delete(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, value: object
) -> None:
    monkeypatch.setattr(celery_app, "AsyncResult", _result("SUCCESS", value))
    assert client.get(f"/api/v1/recordings/bulk-delete/{uuid.uuid4()}").status_code == 404


def test_the_task_deletes_in_a_worker_session(monkeypatch: pytest.MonkeyPatch) -> None:
    from contextlib import nullcontext

    from app.workers import deletes

    ids = [uuid.uuid4(), uuid.uuid4()]
    seen: list[list[uuid.UUID]] = []

    def delete(_db: Any, _store: Any, asked: list[uuid.UUID]) -> recordings.BulkDeleted:
        seen.append(asked)
        return recordings.BulkDeleted(deleted=2, busy=0, failed=0, files_left=0)

    monkeypatch.setattr(deletes, "session_scope", lambda: nullcontext(Log()))
    monkeypatch.setattr(deletes, "get_storage", lambda: Log())
    monkeypatch.setattr(deletes.recordings, "delete_recordings", delete)
    result = deletes.delete_recordings.run(recording_ids=[str(i) for i in ids])
    assert result == DONE | {"deleted": 2} and seen == [ids]
    assert celery_app.conf.task_routes[deletes.delete_recordings.name] == {"queue": "cpu"}
    assert "app.workers.deletes" in celery_app.conf.include
