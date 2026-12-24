"""An identity's voice centroid follows the speakers it has: moving a speaker away, by creating an
identity or merging speakers, recomputes the identity that lost it (the repository is faked)."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.db.models import Identity, Speaker
from app.repositories import speakers as repo
from app.repositories import voiceprints
from app.schemas.speakers import IdentityCreate, SpeakerMerge
from app.services import identities, speakers

X, Y = [1.0, 0.0], [0.0, 1.0]
SPACE = 7  # one model made every voiceprint here


def _speaker(pk: int, identity_id: int | None, vector: list[float]) -> Speaker:
    return Speaker(
        id=pk,
        public_id=uuid4(),
        recording_id=1,
        identity_id=identity_id,
        embedding=vector,
        speech_s=1.0,
        segment_count=1,
        local_label=f"SPEAKER_{pk:02d}",
    )


def _world(
    monkeypatch: pytest.MonkeyPatch, rows: list[Speaker], idents: dict[int, Identity]
) -> MagicMock:
    """A session and repository over `rows` and `idents`."""
    deleted: list[Speaker] = []
    db = MagicMock()

    def add(row: Identity) -> None:
        row.id, row.public_id, row.created_at = 99, uuid4(), datetime.now(UTC)
        idents[row.id] = row

    db.add.side_effect = add
    db.delete.side_effect = deleted.append
    db.get.side_effect = lambda _model, pk: idents.get(pk)

    def by_public_id(_db: object, public_id: object, **_: object) -> Speaker | None:
        return next((s for s in rows if s.public_id == public_id), None)

    fakes = {
        "by_public_id": by_public_id,
        "by_public_ids": lambda _db, ids: [s for s in rows if s.public_id in ids],
        "embeddings_of_identity": lambda _db, iid, spaces: [
            list(s.embedding)
            for s in rows
            if s.identity_id == iid and s not in deleted and SPACE in spaces
        ],
        "identities_by_ids": lambda _db, ids: {i: idents[i] for i in ids if i in idents},
        "identity_name_taken": lambda _db, _name: False,
        "appearance_counts": lambda _db, _ids: {},
        "recording_refs": lambda _db, ids: {i: (uuid4(), "rec") for i in ids},
        "reassign_annotations": lambda *_: None,
        "turn_stats": lambda *_: (2.0, 2),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(repo, name, fake)
    monkeypatch.setattr(voiceprints, "of_speakers", lambda _db, ids: dict.fromkeys(ids, SPACE))
    monkeypatch.setattr(voiceprints, "comparable", lambda _db, space: [space])
    monkeypatch.setattr(voiceprints, "newest_of_identity", lambda *_: SPACE)
    return db


def _identity(pk: int, centroid: list[float]) -> Identity:
    return Identity(id=pk, public_id=uuid4(), name=f"p{pk}", centroid=centroid, verified=False)


def test_new_identity_recomputes_the_one_it_took_speakers_from(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    moved, kept = _speaker(1, 1, X), _speaker(2, 1, Y)
    idents = {1: _identity(1, [0.7, 0.7])}
    db = _world(monkeypatch, [moved, kept], idents)
    identities.create_identity(db, IdentityCreate(name="New", speaker_ids=[moved.public_id]))
    assert idents[1].centroid == pytest.approx(Y)
    assert idents[99].centroid == pytest.approx(X) and idents[99].voice_space_id == SPACE


def test_merging_speakers_recomputes_the_identities_of_the_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target, source = _speaker(1, None, X), _speaker(2, 5, Y)
    idents = {5: _identity(5, Y)}
    db = _world(monkeypatch, [target, source], idents)
    speakers.merge_speakers(
        db, SpeakerMerge(source_ids=[source.public_id], target_id=target.public_id)
    )
    assert (idents[5].centroid, idents[5].voice_space_id) == (None, None)
