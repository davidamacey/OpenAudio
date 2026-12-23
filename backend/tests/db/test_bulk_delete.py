"""Bulk delete against the real schema: cascade, files, unknown ids."""

from __future__ import annotations

import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy.orm import Session

from app.db.enums import Derivation, JobStatus, RequestedVia
from app.db.models import Job
from app.jobs import flow
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as recordings_repo
from app.schemas.recordings import BatchRequest
from app.schemas.speakers import IdentityCreate
from app.services import identities, recordings, work
from app.storage.local import LocalStorage
from tests.db import factories

pytestmark = pytest.mark.db
UI = RequestedVia.ui


def test_recordings_their_versions_and_files_go(db: Session, tmp_path: Path) -> None:
    store = LocalStorage(tmp_path / "media")
    parent = factories.recording(db, original_key=None)
    child = factories.recording(db, parent_id=parent.id, derivation=Derivation.cleaned)
    other = factories.recording(db)
    kept = factories.recording(db)
    ids = [r.public_id for r in (parent, child, other, kept)]
    for rec in (parent, child, other, kept):
        path = store.local_path(f"recordings/{rec.public_id}/canonical.flac")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    # The child is named twice over (itself and through its parent); an unknown id is passed over.
    done = recordings.delete_recordings(db, store, [ids[0], ids[1], ids[2], uuid.uuid4()])
    assert (done.deleted, done.busy) == (3, 0)
    left = recordings.list_recordings(
        db, collection=None, status=None, derivation=None, q=None, cursor=None, limit=50
    )
    assert [r.id for r in left.items] == [ids[3]]
    assert [p.name for p in (store.root / "recordings").iterdir()] == [str(ids[3])]


def test_people_go_and_unknown_ids_are_passed_over(db: Session) -> None:
    one = identities.create_identity(db, IdentityCreate(name="One"))
    two = identities.create_identity(db, IdentityCreate(name="Two"))
    assert identities.delete_identities(db, [one.id, two.id, uuid.uuid4()]) == 2
    page = identities.list_identities(db, q=None, cursor=None, limit=50)
    assert page.items == []


# --- review item 1: a delete ends the jobs it removes, so their batch goes on ----------------


def _clean_batch(db: Session, n: int) -> tuple[Job, list[Job]]:
    recs = [factories.recording(db) for _ in range(n)]
    out = work.batch(
        db, BatchRequest(recording_ids=[r.public_id for r in recs], operation="clean"), via=UI
    )
    batch = jobs_repo.by_public_id(db, out.id)
    assert batch is not None
    work.expand_batch(db, batch.id)
    db.commit()
    return batch, jobs_repo.children(db, batch.id)


def test_deleting_the_active_recordings_of_a_batch_starts_its_next_wave(
    db: Session, sent: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(flow, "get_settings", lambda: SimpleNamespace(batch_wave_size=2))
    batch, kids = _clean_batch(db, 5)
    assert [k.celery_id is not None for k in kids] == [True, True, False, False, False]
    active = [k.recording_id for k in kids[:2]]
    named = [r.public_id for r in recordings_repo.by_ids(db, [i for i in active if i])]
    assert recordings.delete_recordings(db, LocalStorage(tmp_path), named).deleted == 2
    left = jobs_repo.children(db, batch.id)
    assert len(left) == 3 and all(k.celery_id is not None for k in left[:2])
    db.refresh(batch)
    assert batch.status == JobStatus.running


def test_deleting_every_recording_of_a_batch_finishes_it(
    db: Session, sent: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(flow, "get_settings", lambda: SimpleNamespace(batch_wave_size=2))
    batch, kids = _clean_batch(db, 3)
    named = [r.public_id for r in recordings_repo.by_ids(db, [k.recording_id or 0 for k in kids])]
    assert recordings.delete_recordings(db, LocalStorage(tmp_path), named).deleted == 3
    db.refresh(batch)
    assert batch.status == JobStatus.failed and "the recording was deleted" in (batch.error or "")
