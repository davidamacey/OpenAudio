"""SQL for recording matches (shared audio found by fingerprints) and the fingerprint index lock."""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Engine, delete, func, insert, or_, select, text, update
from sqlalchemy.orm import Session

from app.db.enums import MatchKind, RecordingStatus
from app.db.models import Recording, RecordingMatch

# Advisory lock key for writes to the Olaf index (one writer at a time).
FINGERPRINT_LOCK = 0x6F6C6166  # "olaf"


@contextmanager
def lock_index(engine: Engine) -> Iterator[None]:
    """Hold the index write lock while the block runs, waiting for it as long as it takes.

    A session-level advisory lock, so no transaction stays open while Olaf runs; give it the
    autocommit engine without timeouts (`get_direct_engine`).
    https://www.postgresql.org/docs/18/explicit-locking.html#ADVISORY-LOCKS
    """
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": FINGERPRINT_LOCK})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": FINGERPRINT_LOCK})


def lock_existing(db: Session, recording_ids: Collection[int]) -> set[int]:
    """pk_recordings. Which of these recordings still exist, each locked until commit against a
    delete and against another writer of its matches (FOR NO KEY UPDATE, so rows that only
    reference it are still written). Id order, the order a delete locks a family."""
    return set(
        db.scalars(
            select(Recording.id)
            .where(Recording.id.in_(recording_ids))
            .order_by(Recording.id)
            .with_for_update(key_share=True)
        )
    )


def replace_for(
    db: Session, recording_id: int, run_id: int, rows: Sequence[dict[str, Any]]
) -> None:
    """Every match of the recording, both directions, replaced by this run's; rows naming a
    recording deleted since the query are dropped. The recordings are locked before any match row
    (parent before child). Deletes use ix_recording_matches_recording_id_kind and
    ix_recording_matches_other_recording_id."""
    named = {recording_id}.union(*({r["recording_id"], r["other_recording_id"]} for r in rows))
    present = lock_existing(db, named)
    kept = [
        {**r, "run_id": run_id}
        for r in rows
        if r["recording_id"] in present and r["other_recording_id"] in present
    ]
    db.execute(
        delete(RecordingMatch).where(
            or_(
                RecordingMatch.recording_id == recording_id,
                RecordingMatch.other_recording_id == recording_id,
            )
        )
    )
    if kept:
        db.execute(insert(RecordingMatch), kept)
    db.execute(
        update(Recording)
        .where(Recording.id == recording_id)
        .values(fingerprinted_at=datetime.now(UTC))
    )


def of_recording(db: Session, recording_id: int, *, limit: int) -> tuple[list[RecordingMatch], int]:
    """ix_recording_matches_recording_id_kind; duplicates first, then by score: at most `limit`
    of the recording's matches, and how many it has (counted before the limit, one query)."""
    rows = db.execute(
        select(RecordingMatch, func.count().over())
        .where(RecordingMatch.recording_id == recording_id)
        .order_by(RecordingMatch.kind, RecordingMatch.score.desc(), RecordingMatch.id)
        .limit(limit)
    ).all()
    return [row[0] for row in rows], int(rows[0][1]) if rows else 0


def duplicate_counts(db: Session, recording_ids: Sequence[int]) -> dict[int, int]:
    """ix_recording_matches_recording_id_kind; one query for a page."""
    if not recording_ids:
        return {}
    rows = db.execute(
        select(RecordingMatch.recording_id, func.count())
        .where(
            RecordingMatch.recording_id.in_(recording_ids),
            RecordingMatch.kind == MatchKind.duplicate,
        )
        .group_by(RecordingMatch.recording_id)
    )
    return {int(r): int(n) for r, n in rows}


def indexed_originals(db: Session, public_ids: Sequence[str]) -> dict[str, tuple[int, float]]:
    """Ready recordings among the ids Olaf returned: public id -> (id, duration). Ids of deleted
    recordings (still in the index until a rebuild) are not found and so dropped."""
    wanted: list[UUID] = []
    for p in set(public_ids):
        try:
            wanted.append(UUID(p))
        except ValueError:
            continue
    if not wanted:
        return {}
    rows = db.execute(
        select(Recording.public_id, Recording.id, Recording.duration_s).where(
            Recording.public_id.in_(wanted), Recording.status == RecordingStatus.ready
        )
    )
    return {str(p): (int(i), float(d or 0.0)) for p, i, d in rows}
