"""Bulk delete without a database: the bound, one transaction, files removed after the commit."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.services import identities, recordings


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

    def delete(self, row: object) -> None:
        self.calls.append("delete")

    def delete_prefix(self, prefix: str) -> None:
        self.calls.append(f"files {prefix}")


def test_recordings_go_in_one_transaction_and_files_after_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    family = [SimpleNamespace(id=n, public_id=uuid.uuid4()) for n in (1, 2)]
    log = Log()
    monkeypatch.setattr(recordings.repo, "families", lambda _db, _ids: family)
    monkeypatch.setattr(recordings.repo, "delete_by_ids", lambda _db, _ids: log.calls.append("sql"))
    monkeypatch.setattr(recordings.jobs_repo, "ids_for_recordings", lambda _db, _ids: [])
    monkeypatch.setattr(recordings.jobs_repo, "outputs_of", lambda _db, _ids: {})
    asked = [family[0].public_id, uuid.uuid4()]
    assert recordings.delete_recordings(cast(Any, log), cast(Any, log), asked) == 1
    assert log.calls[:2] == ["sql", "commit"]
    assert [c.split()[0] for c in log.calls[2:]] == ["files", "files"]


def test_people_go_in_one_transaction(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [object(), object()]
    log = Log()
    monkeypatch.setattr(identities.repo, "identities_by_public_ids", lambda _db, _ids: rows)
    ids = [uuid.uuid4(), uuid.uuid4()]
    assert identities.delete_identities(cast(Any, log), ids) == 2
    assert log.calls == ["delete", "delete", "commit"]
