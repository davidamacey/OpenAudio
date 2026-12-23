"""Every paged list, one row per page, over rows whose sort values are equal: each row comes once
and in the key's order. A cursor whose row is gone is refused with 400, never answered with a wrong
page. The cursor's own shape is tested without a database (tests/test_paging.py)."""

from __future__ import annotations

import base64
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any, NamedTuple
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Invalid
from app.db.enums import AskEngine, JobKind, JobStatus, Layer, ModelTask, Source
from app.db.models import (
    Annotation,
    Collection,
    Identity,
    Job,
    Recording,
    Speaker,
)
from app.repositories import questions as questions_repo
from app.schemas.common import Page
from app.services import ask, collections, identities, jobs, labels, recordings
from tests.db import factories

pytestmark = pytest.mark.db

STAMP = datetime(2026, 1, 1, tzinfo=UTC)


class Listing(NamedTuple):
    fetch: Callable[[str | None], Page[Any]]  # one row per page
    public_id: Callable[[Any], UUID]  # of a wire item
    rows: Sequence[Any]  # the rows made here, in the order the list must give them


def _add(db: Session, rows: list[Any]) -> list[Any]:
    db.add_all(rows)
    db.flush()
    return rows


def _recordings(db: Session) -> Listing:
    rows = [factories.recording(db, name=f"paged {i}", created_at=STAMP) for i in range(3)]
    return Listing(
        lambda cursor: recordings.list_recordings(
            db,
            collection=None,
            status=None,
            derivation=None,
            q="paged",
            cursor=cursor,
            limit=1,
        ),
        lambda item: item.id,
        rows[::-1],
    )


def _collections(db: Session) -> Listing:
    rows = _add(db, [Collection(name=f"paged {uuid4()}", created_at=STAMP) for _ in range(3)])
    return Listing(
        lambda cursor: collections.list_collections(db, cursor=cursor, limit=1),
        lambda item: item.id,
        rows[::-1],
    )


def _identities(db: Session) -> Listing:
    rows = _add(db, [Identity(name=f"paged {uuid4()}", created_at=STAMP) for _ in range(3)])
    return Listing(
        lambda cursor: identities.list_identities(db, q="paged", cursor=cursor, limit=1),
        lambda item: item.id,
        rows[::-1],
    )


def _jobs(db: Session) -> Listing:
    rec = factories.recording(db)
    rows = _add(
        db,
        [
            Job(
                kind=JobKind.vad,
                status=JobStatus.succeeded,
                recording_id=rec.id,
                params={},
                result={},
                created_at=STAMP,
            )
            for _ in range(3)
        ],
    )
    return Listing(
        lambda cursor: jobs.list_jobs(
            db, status=None, recording=rec.public_id, kind=None, cursor=cursor, limit=1
        ),
        lambda item: item.id,
        rows[::-1],
    )


def _questions(db: Session) -> Listing:
    rec = factories.recording(db)
    rows = [
        questions_repo.create(
            db,
            recording_id=rec.id,
            engine=AskEngine.read,
            question=f"question {i}",
            start_s=None,
            end_s=None,
        )
        for i in range(3)
    ]
    for row in rows:
        row.created_at = STAMP
    db.flush()
    return Listing(
        lambda cursor: ask.questions(db, rec.public_id, cursor=cursor, limit=1),
        lambda item: item.id,
        rows[::-1],
    )


def _same_span(db: Session, **kw: Any) -> tuple[Recording, list[Annotation]]:
    rec = factories.recording(db)
    return rec, [factories.annotation(db, rec, 1.0, 2.0, **kw) for _ in range(3)]


def _annotations(db: Session) -> Listing:
    rec, rows = _same_span(db)
    return Listing(
        lambda cursor: labels.list_annotations(
            db, rec.public_id, layer=None, cursor=cursor, limit=1
        ),
        lambda item: item.id,
        rows,
    )


def _transcript(db: Session) -> Listing:
    rec, rows = _same_span(db, layer=Layer.transcript)
    return Listing(
        lambda cursor: labels.transcript(db, rec.public_id, cursor=cursor, limit=1),
        lambda item: item.annotation.id,
        rows,
    )


def _review(db: Session) -> Listing:
    # 0.1 has no exact REAL form, the case where a comparison in double precision repeats rows.
    _rec, rows = _same_span(db, layer=Layer.event, source=Source.model, confidence=0.1)
    return Listing(
        lambda cursor: labels.review(
            db, layer=Layer.event, max_confidence=0.5, cursor=cursor, limit=1
        ),
        lambda item: item.annotation.id,
        rows,
    )


def _search(db: Session) -> Listing:
    _rec, rows = _same_span(db, label="paged zebra")
    return Listing(
        lambda cursor: labels.search(db, "paged zebra", layer=None, cursor=cursor, limit=1),
        lambda item: item.annotation.id,
        rows[::-1],
    )


def _appearances(db: Session) -> Listing:
    rec = factories.recording(db)
    run = factories.run(db, rec, ModelTask.diarization)
    identity = _add(db, [Identity(name=f"paged {uuid4()}")])[0]
    rows: list[Speaker] = [factories.speaker(db, rec, run, f"SPEAKER_0{i}", None) for i in range(3)]
    for row in rows:
        row.identity_id = identity.id
    db.flush()
    return Listing(
        lambda cursor: identities.appearances(db, identity.public_id, cursor=cursor, limit=1),
        lambda item: item.speaker.id,
        rows,
    )


LISTINGS: list[Callable[[Session], Listing]] = [
    _recordings,
    _collections,
    _identities,
    _jobs,
    _questions,
    _annotations,
    _transcript,
    _review,
    _search,
    _appearances,
]


def _name(make: Callable[[Session], Listing]) -> str:
    return make.__name__.strip("_")


@pytest.mark.parametrize("make", LISTINGS, ids=_name)
def test_rows_with_equal_sort_values_are_each_listed_once(
    db: Session, make: Callable[[Session], Listing]
) -> None:
    listing = make(db)
    seen: list[UUID] = []
    cursor = None
    for _ in range(100):  # a cursor that does not advance must not hang the test
        page = listing.fetch(cursor)
        seen += [listing.public_id(item) for item in page.items]
        cursor = page.next_cursor
        if cursor is None:
            break
    assert cursor is None
    assert len(seen) == len(set(seen)), "a row was listed twice"
    made = [row.public_id for row in listing.rows]
    # Collections can hold other tests' rows: compare the rows made here, in order.
    assert [public_id for public_id in seen if public_id in made] == made


@pytest.mark.parametrize("make", LISTINGS, ids=_name)
def test_a_cursor_of_a_deleted_row_is_refused(
    db: Session, make: Callable[[Session], Listing]
) -> None:
    listing = make(db)
    first = listing.fetch(None)
    last = listing.public_id(first.items[-1])
    assert first.next_cursor is not None
    # Every cursor starts with the public id of the page's last row (some carry its sort value).
    assert _raw(first.next_cursor)[:16] == last.bytes
    # Whatever row the cursor names: collections can hold other tests' rows.
    model = type(listing.rows[0])
    row = db.scalars(select(model).where(model.public_id == last)).one()
    db.delete(row)
    db.flush()
    with pytest.raises(Invalid) as caught:
        listing.fetch(first.next_cursor)
    assert (caught.value.status, caught.value.code) == (400, "bad_cursor")


def _raw(cursor: str) -> bytes:
    return base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))


# --- review item 7: editing the row a cursor names ---------------------------------------------


def _four(db: Session, layer: Layer) -> tuple[Recording, list[Annotation]]:
    rec = factories.recording(db)
    return rec, [
        factories.annotation(db, rec, float(i), i + 0.5, layer=layer) for i in (1, 2, 3, 4)
    ]


def _page(db: Session, rec: Recording, layer: Layer, cursor: str | None) -> Page[Any]:
    if layer == Layer.transcript:
        return labels.transcript(db, rec.public_id, cursor=cursor, limit=2)
    return labels.list_annotations(db, rec.public_id, layer=layer, cursor=cursor, limit=2)


def _ids(page: Page[Any]) -> list[UUID]:
    return [getattr(item, "annotation", item).id for item in page.items]


@pytest.mark.parametrize(
    "layer", [Layer.event, Layer.transcript], ids=["annotations", "transcript"]
)
@pytest.mark.parametrize("moved_to", [0.25, 10.0], ids=["earlier", "later"])
def test_editing_the_cursor_row_between_pages_skips_and_repeats_nothing(
    db: Session, layer: Layer, moved_to: float
) -> None:
    rec, rows = _four(db, layer)
    first = _page(db, rec, layer, None)
    assert _ids(first) == [rows[0].public_id, rows[1].public_id]
    rows[1].start_s, rows[1].end_s = moved_to, moved_to + 0.5
    db.flush()
    rest = _ids(_page(db, rec, layer, first.next_cursor))
    assert rest[:2] == [rows[2].public_id, rows[3].public_id], "a row after the cursor was skipped"
    assert rows[0].public_id not in rest, "a row before the cursor came again"
