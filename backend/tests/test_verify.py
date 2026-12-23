"""The integrity check runs as a task: the request answers 202 and hashes nothing, and no
transaction is open while the file is read (hardening item 11)."""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, BinaryIO

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.app import create_app
from app.core.celery import celery_app
from app.core.config import get_settings
from app.db.session import get_db
from app.repositories import recordings as repo
from app.services import recordings
from app.storage.local import LocalStorage, get_storage

AUDIO = b"RIFF-the-original"
SHA = hashlib.sha256(AUDIO).hexdigest()


class _Db:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    def commit(self) -> None:
        self.events.append("commit")


class _Store(LocalStorage):
    def __init__(self, root: Path, events: list[str]) -> None:
        super().__init__(root)
        self.events = events

    def open(self, key: str) -> BinaryIO:
        self.events.append("read")
        return super().open(key)

    def local_path(self, key: str) -> Path:
        self.events.append("read")
        return super().local_path(key)


@pytest.fixture
def events() -> list[str]:
    return []


@pytest.fixture
def rec(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    row = SimpleNamespace(
        public_id=uuid.uuid4(), source_sha256=SHA, original_key="a/original.wav", canonical_key=None
    )
    monkeypatch.setattr(
        repo, "by_public_id", lambda _db, rid, **_: row if rid == row.public_id else None
    )
    return row


@pytest.fixture
def store(tmp_path: Path, events: list[str]) -> _Store:
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "original.wav").write_bytes(AUDIO)
    return _Store(tmp_path, events)


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, dict[str, Any]]]:
    calls: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(celery_app, "send_task", lambda name, **kw: calls.append((name, kw)))
    return calls


@pytest.fixture
def client(store: _Store, events: list[str]) -> TestClient:
    app = create_app(get_settings())
    app.dependency_overrides[get_db] = lambda: _Db(events)
    app.dependency_overrides[get_storage] = lambda: store
    return TestClient(app, raise_server_exceptions=False)


def test_the_request_queues_the_check_and_reads_nothing(
    client: TestClient,
    rec: SimpleNamespace,
    events: list[str],
    sent: list[tuple[str, dict[str, Any]]],
) -> None:
    resp = client.post(f"/api/v1/recordings/{rec.public_id}/verify")
    assert resp.status_code == 202 and "read" not in events
    body = resp.json()
    assert body["status"] == "pending" and body["report"] is None
    assert body["recording_id"] == str(rec.public_id)
    [(name, options)] = sent
    assert name == "openaudio.verify_original"
    assert options["task_id"] == body["check_id"] and options["queue"] == "cpu"
    assert options["kwargs"] == {"recording_id": str(rec.public_id)}
    assert options["expires"] > 0 and options["ignore_result"] is False


def test_a_check_of_an_unknown_recording_is_404_and_queues_nothing(
    client: TestClient, rec: SimpleNamespace, sent: list[tuple[str, dict[str, Any]]]
) -> None:
    assert client.post(f"/api/v1/recordings/{uuid.uuid4()}/verify").status_code == 404
    assert sent == []


def test_a_queue_that_cannot_be_reached_is_503(
    client: TestClient, rec: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(*_: object, **__: object) -> None:
        raise OSError("connection refused")

    monkeypatch.setattr(celery_app, "send_task", down)
    resp = client.post(f"/api/v1/recordings/{rec.public_id}/verify")
    assert resp.status_code == 503 and resp.json()["code"] == "unavailable"


def test_no_transaction_is_open_while_the_file_is_hashed(
    rec: SimpleNamespace, store: _Store, events: list[str]
) -> None:
    report = recordings.verify_original(_Db(events), store, rec.public_id)
    assert events[0] == "commit" and "read" in events
    assert report.ok and report.computed_sha256 == SHA


def test_the_task_checks_the_file_in_a_worker_session(
    rec: SimpleNamespace, store: _Store, events: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import nullcontext

    from app.workers import verify

    monkeypatch.setattr(verify, "session_scope", lambda: nullcontext(_Db(events)))
    monkeypatch.setattr(verify, "get_storage", lambda: store)
    result = verify.verify_original.run(recording_id=str(rec.public_id))
    assert result["ok"] is True and result["recording_id"] == str(rec.public_id)
    assert celery_app.conf.task_routes[verify.verify_original.name] == {"queue": "cpu"}
    assert "app.workers.verify" in celery_app.conf.include


def _result(state: str, value: object = None) -> Callable[[str], SimpleNamespace]:
    return lambda _id: SimpleNamespace(state=state, result=value)


def _status(client: TestClient, recording_id: uuid.UUID) -> Any:
    return client.get(f"/api/v1/recordings/{recording_id}/verify/{uuid.uuid4()}")


def _report(recording_id: uuid.UUID) -> dict[str, Any]:
    return {
        "recording_id": str(recording_id),
        "stored_sha256": SHA,
        "computed_sha256": SHA,
        "ok": True,
        "detail": "the original is unchanged",
    }


@pytest.mark.parametrize(
    ("state", "value", "status"),
    [
        ("PENDING", None, "pending"),
        ("STARTED", None, "pending"),
        ("FAILURE", OSError("/data/media/secret"), "failed"),
        ("REVOKED", None, "failed"),
    ],
)
def test_the_status_of_a_check(
    client: TestClient,
    rec: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    state: str,
    value: object,
    status: str,
) -> None:
    monkeypatch.setattr(celery_app, "AsyncResult", _result(state, value))
    body = _status(client, rec.public_id).json()
    assert body["status"] == status and body["report"] is None
    assert (body["error"] is None) == (status == "pending")
    assert "/data" not in (body["error"] or "")


def test_a_finished_check_carries_its_report(
    client: TestClient, rec: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(celery_app, "AsyncResult", _result("SUCCESS", _report(rec.public_id)))
    body = _status(client, rec.public_id).json()
    assert body["status"] == "done" and body["report"]["ok"] is True


@pytest.mark.parametrize("value", [_report(uuid.uuid4()), [0.1, 0.2]])
def test_another_tasks_result_is_not_shown(
    client: TestClient,
    rec: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    value: object,
) -> None:
    monkeypatch.setattr(celery_app, "AsyncResult", _result("SUCCESS", value))
    resp = _status(client, rec.public_id)
    assert resp.status_code == 404 and resp.json()["detail"] == "check not found"


def test_a_result_store_that_cannot_be_reached_is_503(
    client: TestClient, rec: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    class _Down:
        @property
        def state(self) -> str:
            raise RedisConnectionError("down")

    monkeypatch.setattr(celery_app, "AsyncResult", lambda _id: _Down())
    assert _status(client, rec.public_id).status_code == 503
