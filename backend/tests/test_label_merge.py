"""Merging transcript annotations removes their words in one statement, not one per row."""

from __future__ import annotations

from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.db.enums import Layer, Source
from app.db.models import Annotation
from app.repositories import labels as repo
from app.services import labels


def test_merge_deletes_the_words_in_one_call(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        Annotation(
            id=i,
            public_id=uuid4(),
            recording_id=1,
            layer=Layer.transcript,
            source=Source.human,
            start_s=float(i),
            end_s=i + 1.0,
            label="w",
        )
        for i in (1, 2, 3)
    ]
    deletes: list[object] = []
    monkeypatch.setattr(repo, "by_public_ids", lambda *_, **__: rows)
    monkeypatch.setattr(repo, "words_of", lambda *_: {})
    monkeypatch.setattr(repo, "delete_words", lambda _db, ids: deletes.append(ids))
    monkeypatch.setattr(labels, "to_wire", lambda _db, out: out)
    labels.merge_annotations(MagicMock(), [r.public_id for r in rows])
    assert deletes == [[1, 2, 3]]
