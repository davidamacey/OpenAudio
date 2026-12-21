"""SQL for embedded audio windows: write a run's windows, cosine top k, a range's windows."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import and_, insert, or_, select
from sqlalchemy.orm import Session

from app.db.models import AudioWindow, CollectionRecording, Recording


def add_windows(
    db: Session,
    recording_id: int,
    run_id: int,
    rows: Sequence[tuple[float, float, list[float]]],
) -> int:
    if not rows:
        return 0
    db.execute(
        insert(AudioWindow),
        [
            {
                "recording_id": recording_id,
                "run_id": run_id,
                "start_s": a,
                "end_s": b,
                "embedding": vec,
            }
            for a, b, vec in rows
        ],
    )
    return len(rows)


def nearest(
    db: Session,
    embedding: list[float],
    *,
    k: int,
    collection_id: int | None = None,
    exclude: tuple[int, float, float] | None = None,
) -> list[tuple[int, float, float, float]]:
    """ix_audio_windows_embedding_vchordrq: top k windows by cosine as (recording id, start, end,
    similarity). `exclude` drops one recording's windows overlapping a range (the query itself)."""
    distance = AudioWindow.embedding.cosine_distance(embedding)
    stmt = select(AudioWindow.recording_id, AudioWindow.start_s, AudioWindow.end_s, distance)
    if collection_id is not None:
        stmt = stmt.where(
            AudioWindow.recording_id.in_(
                select(CollectionRecording.recording_id).where(
                    CollectionRecording.collection_id == collection_id
                )
            )
        )
    if exclude is not None:
        rec_id, start, end = exclude
        stmt = stmt.where(
            or_(
                AudioWindow.recording_id != rec_id,
                AudioWindow.end_s <= start,
                AudioWindow.start_s >= end,
            )
        )
    rows = db.execute(stmt.order_by(distance).limit(k))
    return [(int(r), float(a), float(b), 1.0 - float(d)) for r, a, b, d in rows]


def in_range(db: Session, recording_id: int, start_s: float, end_s: float) -> list[list[float]]:
    """ix_audio_windows_recording_id_start_s: embeddings of the windows overlapping a range."""
    rows = db.scalars(
        select(AudioWindow.embedding)
        .where(
            and_(
                AudioWindow.recording_id == recording_id,
                AudioWindow.start_s < end_s,
                AudioWindow.end_s > start_s,
            )
        )
        .order_by(AudioWindow.start_s)
    )
    return [[float(x) for x in vec] for vec in rows]


def recordings(db: Session, ids: Sequence[int]) -> dict[int, Recording]:
    if not ids:
        return {}
    return {r.id: r for r in db.scalars(select(Recording).where(Recording.id.in_(set(ids))))}
