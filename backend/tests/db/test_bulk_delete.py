"""Bulk delete against the real schema: cascade, files, unknown ids."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.db.enums import Derivation
from app.schemas.speakers import IdentityCreate
from app.services import identities, recordings
from app.storage.local import LocalStorage
from tests.db import factories

pytestmark = pytest.mark.db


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
    assert recordings.delete_recordings(db, store, [ids[0], ids[1], ids[2], uuid.uuid4()]) == 3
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
