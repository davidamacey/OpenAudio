"""A cursor leaves the backend, so it names a row by its public id and holds no integer key.

Every list function runs against fake repository rows; the database side is in
tests/db/test_paging_db.py.
"""

from __future__ import annotations

import base64
import json
import math
import struct
from collections.abc import Callable
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from app.core.errors import Invalid
from app.repositories import paging
from app.schemas.annotations import Annotation
from app.schemas.speakers import Speaker
from app.schemas.understanding import Question
from app.services import ask, collections, identities, jobs, labels, recordings

Patch = pytest.MonkeyPatch
DB: Any = None  # every query is replaced


def _rows() -> list[SimpleNamespace]:
    """Two rows for a page of one, so there is a next page."""
    return [
        SimpleNamespace(
            id=key,
            public_id=uuid4(),
            created_at=datetime(2026, 1, 1, tzinfo=UTC),
            start_s=1.5,
            confidence=0.25,
            recording_id=7,
        )
        for key in (4711, 4712)
    ]


def _recordings(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(recordings.repo, "list_page", lambda *_a, **_k: rows)
    mp.setattr(recordings.views, "recordings", lambda *_a: [])
    return recordings.list_recordings(
        DB, collection=None, status=None, derivation=None, q=None, cursor=None, limit=1
    )


def _collections(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(collections.repo, "list_page", lambda *_a, **_k: rows)
    mp.setattr(collections, "_wire", lambda *_a: [])
    return collections.list_collections(DB, cursor=None, limit=1)


def _jobs(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(jobs.repo, "list_page", lambda *_a, **_k: rows)
    mp.setattr(jobs.views, "jobs", lambda *_a: [])
    return jobs.list_jobs(DB, status=None, recording=None, kind=None, cursor=None, limit=1)


def _identities(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(identities.repo, "identities_page", lambda *_a, **_k: rows)
    mp.setattr(identities, "_wire", lambda *_a: [])
    return identities.list_identities(DB, q=None, cursor=None, limit=1)


def _appearances(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(identities.repo, "identity_by_public_id", lambda *_a: SimpleNamespace(id=3))
    mp.setattr(identities.repo, "speakers_of_identity", lambda *_a, **_k: rows)
    mp.setattr(identities.repo, "recording_refs", lambda *_a: {7: (uuid4(), "rec")})
    mp.setattr(identities.speakers_service, "to_wire", lambda *_a: [Speaker.model_construct()])
    return identities.appearances(DB, uuid4(), cursor=None, limit=1)


def _questions(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(ask, "get_row", lambda *_a: SimpleNamespace(id=7))
    mp.setattr(ask.repo, "page", lambda *_a, **_k: [(r, None, None) for r in rows])
    mp.setattr(ask, "to_wire", lambda *_a: Question.model_construct())
    return ask.questions(DB, uuid4(), cursor=None, limit=1)


def _annotation_page(mp: Patch, rows: list[SimpleNamespace]) -> None:
    mp.setattr(labels, "get_recording_row", lambda *_a: SimpleNamespace(id=7))
    mp.setattr(labels.repo, "list_page", lambda *_a, **_k: rows)
    mp.setattr(labels, "to_wire", lambda _db, page: [Annotation.model_construct() for _ in page])


def _annotations(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    _annotation_page(mp, rows)
    return labels.list_annotations(DB, uuid4(), layer=None, cursor=None, limit=1)


def _transcript(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    _annotation_page(mp, rows)
    mp.setattr(labels.repo, "words_of", lambda *_a: {})
    mp.setattr(labels.repo, "speaker_public_ids", lambda *_a: {})
    return labels.transcript(DB, uuid4(), cursor=None, limit=1)


def _review(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(labels.repo, "review_page", lambda *_a, **_k: rows)
    mp.setattr(labels, "_review_items", lambda *_a: [])
    return labels.review(DB, layer=None, max_confidence=0.5, cursor=None, limit=1)


def _search(mp: Patch, rows: list[SimpleNamespace]) -> Any:
    mp.setattr(labels.repo, "search_page", lambda *_a, **_k: rows)
    mp.setattr(labels, "_review_items", lambda *_a: [])
    return labels.search(DB, "x", layer=None, cursor=None, limit=1)


LISTS: list[Callable[[Patch, list[SimpleNamespace]], Any]] = [
    _recordings,
    _collections,
    _jobs,
    _identities,
    _appearances,
    _questions,
    _review,
    _search,
]
# Sorted by a column a person can edit (start_s): the cursor also carries the value the page ended
# on, so an edit of that row between pages neither skips nor repeats the rows after it.
KEYED_LISTS: list[Callable[[Patch, list[SimpleNamespace]], Any]] = [_annotations, _transcript]


def _raw(cursor: str) -> bytes:
    return base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))


@pytest.mark.parametrize("listing", LISTS, ids=lambda f: f.__name__.strip("_"))
def test_the_next_cursor_holds_only_the_last_rows_public_id(
    monkeypatch: Patch, listing: Callable[[Patch, list[SimpleNamespace]], Any]
) -> None:
    rows = _rows()
    cursor = listing(monkeypatch, rows).next_cursor
    assert _raw(cursor) == rows[0].public_id.bytes


@pytest.mark.parametrize("listing", KEYED_LISTS, ids=lambda f: f.__name__.strip("_"))
def test_a_time_ordered_cursor_holds_the_public_id_and_the_start_it_ended_on(
    monkeypatch: Patch, listing: Callable[[Patch, list[SimpleNamespace]], Any]
) -> None:
    rows = _rows()
    cursor = listing(monkeypatch, rows).next_cursor
    assert _raw(cursor) == rows[0].public_id.bytes + struct.pack(">d", rows[0].start_s)
    assert paging.decode_keyed_cursor(cursor) == (rows[0].public_id, rows[0].start_s)


@pytest.mark.parametrize(
    "raw",
    [uuid4().bytes, uuid4().bytes + struct.pack(">d", math.nan), b"x" * 30],
    ids=["no-start", "not-a-number", "wrong-length"],
)
def test_a_time_ordered_cursor_without_a_start_is_refused(raw: bytes) -> None:
    cursor = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    with pytest.raises(Invalid) as caught:
        paging.decode_keyed_cursor(cursor)
    assert caught.value.code == "bad_cursor"


@pytest.mark.parametrize(
    "cursor",
    [
        base64.urlsafe_b64encode(json.dumps(["2026-01-01T00:00:00+00:00", 5]).encode()).decode(),
        "not-a-cursor",
        "é",
    ],
    ids=["integer-key", "garbage", "not-ascii"],
)
def test_a_cursor_that_is_not_a_public_id_is_refused(monkeypatch: Patch, cursor: str) -> None:
    monkeypatch.setattr(collections.repo, "list_page", lambda *_a, **_k: [])
    monkeypatch.setattr(collections, "_wire", lambda *_a: [])
    with pytest.raises(Invalid) as caught:
        collections.list_collections(DB, cursor=cursor, limit=1)
    assert (caught.value.status, caught.value.code) == (400, "bad_cursor")
