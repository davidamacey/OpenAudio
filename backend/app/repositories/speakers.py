"""SQL for speakers and identities, including the vchordrq cosine searches (A8, BE C4)."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from uuid import UUID

from sqlalchemy import and_, exists, func, or_, select, update
from sqlalchemy.orm import Session

from app.db.enums import Layer
from app.db.models import (
    AnalysisRun,
    Annotation,
    CollectionRecording,
    Identity,
    Recording,
    Speaker,
    TranscriptWord,
)
from app.repositories.paging import cursor_row, escape_like


def recording_of(db: Session, public_id: UUID) -> int | None:
    """uq_speakers_public_id. The key alone, so a later lock of the speaker reads it fresh."""
    return db.scalar(select(Speaker.recording_id).where(Speaker.public_id == public_id))


def recordings_of(db: Session, public_ids: Sequence[UUID]) -> list[int]:
    """uq_speakers_public_id: the recordings these speakers are in."""
    if not public_ids:
        return []
    found = select(Speaker.recording_id).where(Speaker.public_id.in_(public_ids)).distinct()
    return list(db.scalars(found))


def by_public_id(db: Session, public_id: UUID, *, for_update: bool = False) -> Speaker | None:
    """uq_speakers_public_id."""
    stmt = select(Speaker).where(Speaker.public_id == public_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).one_or_none()


def by_public_ids(db: Session, public_ids: Sequence[UUID]) -> list[Speaker]:
    if not public_ids:
        return []
    return list(
        db.scalars(select(Speaker).where(Speaker.public_id.in_(public_ids)).with_for_update())
    )


def of_recording(db: Session, recording_id: int) -> list[Speaker]:
    """uq_speakers_recording_id (recording_id, run_id, local_label)."""
    return list(
        db.scalars(
            select(Speaker)
            .where(Speaker.recording_id == recording_id)
            .order_by(Speaker.local_label, Speaker.id)
        )
    )


def of_collection(db: Session, collection_id: int) -> list[Speaker]:
    """Membership through collection_recordings (BE M9), never a copied collection id."""
    return list(
        db.scalars(
            select(Speaker)
            .join(CollectionRecording, CollectionRecording.recording_id == Speaker.recording_id)
            .where(
                CollectionRecording.collection_id == collection_id, Speaker.embedding.is_not(None)
            )
            .order_by(Speaker.id)
        )
    )


def by_ids(db: Session, ids: Sequence[int]) -> dict[int, Speaker]:
    if not ids:
        return {}
    return {s.id: s for s in db.scalars(select(Speaker).where(Speaker.id.in_(set(ids))))}


def identities_by_ids(db: Session, ids: Sequence[int]) -> dict[int, Identity]:
    if not ids:
        return {}
    return {i.id: i for i in db.scalars(select(Identity).where(Identity.id.in_(set(ids))))}


def people_of(db: Session, recording_ids: Collection[int]) -> list[int]:
    """uq_speakers_recording_id: the identities linked to a speaker of these recordings."""
    if not recording_ids:
        return []
    found = db.scalars(
        select(Speaker.identity_id).where(Speaker.recording_id.in_(recording_ids)).distinct()
    )
    return [i for i in found if i is not None]


def lock_identities(db: Session, ids: Collection[int]) -> set[int]:
    """pk_identities. Those that are there, locked in id order, on every path, so two transactions that
    change the same people wait for each other and never both. FOR NO KEY UPDATE: a link to one of them
    (a foreign key) does not wait, a merge or a deletion of one does."""
    if not ids:
        return set()
    stmt = select(Identity.id).where(Identity.id.in_(ids)).order_by(Identity.id)
    return set(db.scalars(stmt.with_for_update(key_share=True)))


def nearest_identities(
    db: Session, embedding: list[float], *, spaces: Sequence[int], limit: int
) -> list[tuple[Identity, float]]:
    """ix_identities_centroid_vchordrq: ORDER BY centroid <=> :e LIMIT n (cosine distance), among the
    centroids of `spaces` (`voiceprints.comparable`)."""
    distance = Identity.centroid.cosine_distance(embedding)
    rows = db.execute(
        select(Identity, distance.label("d"))
        .where(Identity.centroid.is_not(None), Identity.voice_space_id.in_(spaces))
        .order_by(distance)
        .limit(limit)
    )
    return [(ident, 1.0 - float(d)) for ident, d in rows]


def nearest_speakers(
    db: Session,
    embedding: list[float],
    *,
    spaces: Sequence[int],
    exclude_recording: int,
    limit: int,
) -> list[tuple[Speaker, float]]:
    """ix_speakers_embedding_vchordrq and pk_analysis_runs: top N other recordings' speakers by cosine,
    among the voiceprints of `spaces` (`voiceprints.comparable`)."""
    distance = Speaker.embedding.cosine_distance(embedding)
    rows = db.execute(
        select(Speaker, distance.label("d"))
        .join(AnalysisRun, AnalysisRun.id == Speaker.run_id)
        .where(
            Speaker.embedding.is_not(None),
            Speaker.recording_id != exclude_recording,
            AnalysisRun.model_version_id.in_(spaces),
        )
        .order_by(distance)
        .limit(limit)
    )
    return [(spk, 1.0 - float(d)) for spk, d in rows]


def reassign_annotations(db: Session, source_ids: Sequence[int], target_id: int) -> None:
    """ix_annotations_speaker_id and ix_transcript_words_speaker_id."""
    db.execute(
        update(Annotation).where(Annotation.speaker_id.in_(source_ids)).values(speaker_id=target_id)
    )
    db.execute(
        update(TranscriptWord)
        .where(TranscriptWord.speaker_id.in_(source_ids))
        .values(speaker_id=target_id)
    )


def is_marked(db: Session, speaker_id: int) -> bool:
    """ix_annotations_speaker_id and ix_transcript_words_speaker_id: whether a mark or a word is theirs."""
    mark = exists().where(Annotation.speaker_id == speaker_id)
    word = exists().where(TranscriptWord.speaker_id == speaker_id)
    return bool(db.scalar(select(or_(mark, word))))


def count_turns_again(db: Session, recording_id: int, *, except_run: int) -> None:
    """uq_speakers_recording_id and ix_annotations_speaker_id: the statistics of the speakers that an earlier
    run than this one left, from the turns they still have."""
    own = and_(Annotation.speaker_id == Speaker.id, Annotation.layer == Layer.speaker)
    seconds = func.coalesce(func.sum(Annotation.end_s - Annotation.start_s), 0.0)
    db.execute(
        update(Speaker)
        .where(Speaker.recording_id == recording_id, Speaker.run_id != except_run)
        .values(
            speech_s=select(seconds).where(own).scalar_subquery(),
            segment_count=select(func.count()).where(own).scalar_subquery(),
        ),
        execution_options={"synchronize_session": "fetch"},
    )


def turn_stats(db: Session, speaker_id: int) -> tuple[float, int]:
    """Seconds and number of speaker-layer turns now pointing at the speaker."""
    row = db.execute(
        select(
            func.coalesce(func.sum(Annotation.end_s - Annotation.start_s), 0.0), func.count()
        ).where(Annotation.speaker_id == speaker_id, Annotation.layer == Layer.speaker)
    ).one()
    return float(row[0]), int(row[1])


def recording_refs(db: Session, recording_ids: Sequence[int]) -> dict[int, tuple[UUID, str]]:
    if not recording_ids:
        return {}
    rows = db.execute(
        select(Recording.id, Recording.public_id, Recording.name).where(
            Recording.id.in_(set(recording_ids))
        )
    )
    return {i: (p, n) for i, p, n in rows}


# ---- identities ----------------------------------------------------------------------------------


def identity_by_public_id(
    db: Session, public_id: UUID, *, for_update: bool = False
) -> Identity | None:
    stmt = select(Identity).where(Identity.public_id == public_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).one_or_none()


def identities_by_public_ids(db: Session, public_ids: Sequence[UUID]) -> list[Identity]:
    """uq_identities_public_id. Locked, in the order of `lock_identities`."""
    if not public_ids:
        return []
    stmt = select(Identity).where(Identity.public_id.in_(public_ids)).order_by(Identity.id)
    return list(db.scalars(stmt.with_for_update()))


def identity_name_taken(db: Session, name: str, *, exclude_id: int | None = None) -> bool:
    """uq_identities_lower_name."""
    stmt = select(Identity.id).where(func.lower(Identity.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Identity.id != exclude_id)
    return db.scalars(stmt).first() is not None


def identities_page(
    db: Session, *, q: str | None, after: UUID | None, limit: int
) -> list[Identity]:
    """ix_identities_created_at_id."""
    stmt = select(Identity)
    if q:
        stmt = stmt.where(Identity.name.ilike(f"%{escape_like(q)}%", escape="\\"))
    if after is not None:
        created, iid = cursor_row(db, Identity, after, Identity.created_at, Identity.id)
        stmt = stmt.where(
            or_(
                Identity.created_at < created,
                and_(Identity.created_at == created, Identity.id < iid),
            )
        )
    return list(
        db.scalars(stmt.order_by(Identity.created_at.desc(), Identity.id.desc()).limit(limit + 1))
    )


def appearance_counts(db: Session, identity_ids: Sequence[int]) -> dict[int, int]:
    """ix_speakers_identity_id."""
    if not identity_ids:
        return {}
    rows = db.execute(
        select(Speaker.identity_id, func.count())
        .where(Speaker.identity_id.in_(identity_ids))
        .group_by(Speaker.identity_id)
    )
    return {int(i): int(n) for i, n in rows if i is not None}


def speakers_of_identity(
    db: Session, identity_id: int, *, after: UUID | None, limit: int
) -> list[Speaker]:
    """ix_speakers_identity_id, cursor on id."""
    stmt = select(Speaker).where(Speaker.identity_id == identity_id)
    if after is not None:
        (speaker_id,) = cursor_row(db, Speaker, after, Speaker.id)
        stmt = stmt.where(Speaker.id > speaker_id)
    return list(db.scalars(stmt.order_by(Speaker.id).limit(limit + 1)))


def relink_identity(db: Session, source_ids: Sequence[int], target_id: int) -> None:
    db.execute(
        update(Speaker).where(Speaker.identity_id.in_(source_ids)).values(identity_id=target_id)
    )


def set_voice_stats(db: Session, stats: dict[int, dict[str, float | None]]) -> None:
    """pk_speakers; one UPDATE per speaker of one recording (a handful)."""
    for speaker_id, values in stats.items():
        db.execute(update(Speaker).where(Speaker.id == speaker_id).values(voice_stats=values))
