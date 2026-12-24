"""SQL for annotations, transcript words and label classes. Each query names the index it uses."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import REAL, and_, cast, delete, func, or_, select
from sqlalchemy.orm import Session

from app.db.enums import Layer, Source
from app.db.models import (
    AnalysisRun,
    Annotation,
    LabelClass,
    ModelVersion,
    Speaker,
    TranscriptWord,
)
from app.repositories.paging import cursor_row, escape_like
from app.repositories.run_scores import RETHRESHOLD


def by_public_id(db: Session, public_id: UUID, *, for_update: bool = False) -> Annotation | None:
    """uq_annotations_public_id."""
    stmt = select(Annotation).where(Annotation.public_id == public_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).one_or_none()


def by_public_ids(
    db: Session, public_ids: Sequence[UUID], *, for_update: bool = False
) -> list[Annotation]:
    if not public_ids:
        return []
    stmt = (
        select(Annotation)
        .where(Annotation.public_id.in_(public_ids))
        .order_by(Annotation.start_s, Annotation.id)
    )
    if for_update:
        stmt = stmt.with_for_update()
    return list(db.scalars(stmt))


def list_page(
    db: Session,
    recording_id: int,
    *,
    layer: Layer | None,
    after: tuple[UUID, float] | None,
    limit: int,
) -> list[Annotation]:
    """ix_annotations_recording_layer_start, cursor (start_s, id). The cursor carries the start
    the page ended on (a person may have moved that row since); its public id gives the id."""
    stmt = select(Annotation).where(Annotation.recording_id == recording_id)
    if layer is not None:
        stmt = stmt.where(Annotation.layer == layer)
    if after is not None:
        public_id, start = after
        (aid,) = cursor_row(db, Annotation, public_id, Annotation.id)
        stmt = stmt.where(
            or_(Annotation.start_s > start, and_(Annotation.start_s == start, Annotation.id > aid))
        )
    return list(db.scalars(stmt.order_by(Annotation.start_s, Annotation.id).limit(limit + 1)))


def all_for_export(
    db: Session,
    recording_id: int,
    layers: Sequence[Layer] | None,
    start_s: float | None,
    end_s: float | None,
) -> list[Annotation]:
    """ix_annotations_recording_layer_start; bounded by MAX_AUDIO_SECONDS of material."""
    stmt = select(Annotation).where(Annotation.recording_id == recording_id)
    if layers:
        stmt = stmt.where(Annotation.layer.in_(layers))
    if start_s is not None:
        stmt = stmt.where(Annotation.end_s > start_s)
    if end_s is not None:
        stmt = stmt.where(Annotation.start_s < end_s)
    return list(db.scalars(stmt.order_by(Annotation.start_s, Annotation.id)))


def review_page(
    db: Session,
    *,
    layer: Layer | None,
    max_confidence: float,
    after: UUID | None,
    limit: int,
) -> list[Annotation]:
    """ix_annotations_review (layer, confidence, id) WHERE source = 'model'."""
    stmt = select(Annotation).where(
        Annotation.source == Source.model,
        Annotation.confidence.is_not(None),
        Annotation.confidence <= max_confidence,
    )
    if layer is not None:
        stmt = stmt.where(Annotation.layer == layer)
    if after is not None:
        # The column is REAL: compared in double precision, the last row's own value would not equal
        # itself and the next page would repeat it.
        last, aid = cursor_row(db, Annotation, after, Annotation.confidence, Annotation.id)
        conf = cast(last, REAL)
        stmt = stmt.where(
            or_(
                Annotation.confidence > conf,
                and_(Annotation.confidence == conf, Annotation.id > aid),
            )
        )
    return list(db.scalars(stmt.order_by(Annotation.confidence, Annotation.id).limit(limit + 1)))


def search_page(
    db: Session, q: str, *, layer: Layer | None, after: UUID | None, limit: int
) -> list[Annotation]:
    """ix_annotations_label_trgm (ILIKE with escaped input, BE M12); newest rows first by id."""
    stmt = select(Annotation).where(Annotation.label.ilike(f"%{escape_like(q)}%", escape="\\"))
    if layer is not None:
        stmt = stmt.where(Annotation.layer == layer)
    if after is not None:
        (aid,) = cursor_row(db, Annotation, after, Annotation.id)
        stmt = stmt.where(Annotation.id < aid)
    return list(db.scalars(stmt.order_by(Annotation.id.desc()).limit(limit + 1)))


class RunSource(NamedTuple):
    """What made the annotations of a run."""

    model_key: str
    approximate: bool  # found again from stored scores, not by the model's own analysis


def run_sources(db: Session, run_ids: Sequence[int]) -> dict[int, RunSource]:
    """Primary keys of analysis_runs and model_versions; one query for a page."""
    if not run_ids:
        return {}
    rows = db.execute(
        select(
            AnalysisRun.id,
            ModelVersion.model_key,
            func.coalesce(AnalysisRun.params[RETHRESHOLD].as_boolean(), False),
        )
        .join(ModelVersion, ModelVersion.id == AnalysisRun.model_version_id)
        .where(AnalysisRun.id.in_(set(run_ids)))
    )
    return {run_id: RunSource(key, approximate) for run_id, key, approximate in rows}


def speaker_public_ids(db: Session, speaker_ids: Sequence[int]) -> dict[int, UUID]:
    if not speaker_ids:
        return {}
    rows = db.execute(select(Speaker.id, Speaker.public_id).where(Speaker.id.in_(set(speaker_ids))))
    return dict(rows.all())


def class_public_ids(db: Session, class_ids: Sequence[int]) -> dict[int, UUID]:
    if not class_ids:
        return {}
    rows = db.execute(
        select(LabelClass.id, LabelClass.public_id).where(LabelClass.id.in_(set(class_ids)))
    )
    return dict(rows.all())


def words_of(db: Session, annotation_ids: Sequence[int]) -> dict[int, list[TranscriptWord]]:
    """uq_transcript_words_annotation_id (annotation_id, idx)."""
    out: dict[int, list[TranscriptWord]] = defaultdict(list)
    if not annotation_ids:
        return out
    for w in db.scalars(
        select(TranscriptWord)
        .where(TranscriptWord.annotation_id.in_(annotation_ids))
        .order_by(TranscriptWord.annotation_id, TranscriptWord.idx)
    ):
        out[w.annotation_id].append(w)
    return out


def delete_words(db: Session, annotation_ids: Sequence[int]) -> None:
    """uq_transcript_words_annotation_id."""
    db.execute(delete(TranscriptWord).where(TranscriptWord.annotation_id.in_(annotation_ids)))


def bulk_delete(db: Session, ids: Sequence[int]) -> int:
    result = db.execute(delete(Annotation).where(Annotation.id.in_(ids)).returning(Annotation.id))
    return len(result.all())


def spans_for_public(
    db: Session, recording_id: int, public_ids: Sequence[UUID]
) -> list[tuple[float, float]]:
    rows = db.execute(
        select(Annotation.start_s, Annotation.end_s).where(
            Annotation.recording_id == recording_id, Annotation.public_id.in_(public_ids)
        )
    )
    return [(float(a), float(b)) for a, b in rows]


# ---- label classes -------------------------------------------------------------------------------


def classes(db: Session) -> list[LabelClass]:
    return list(db.scalars(select(LabelClass).order_by(func.lower(LabelClass.name))))


def class_by_public_id(db: Session, public_id: UUID) -> LabelClass | None:
    return db.scalars(select(LabelClass).where(LabelClass.public_id == public_id)).one_or_none()


def class_conflict(
    db: Session, name: str | None, hotkey: str | None, exclude_id: int | None
) -> str | None:
    """uq_label_classes_lower_name and uq_label_classes_hotkey."""
    stmt = select(LabelClass.name, LabelClass.hotkey).where(
        or_(
            func.lower(LabelClass.name) == (name or "").lower(),
            and_(LabelClass.hotkey.is_not(None), LabelClass.hotkey == hotkey),
        )
    )
    if exclude_id is not None:
        stmt = stmt.where(LabelClass.id != exclude_id)
    row = db.execute(stmt).first()
    if row is None:
        return None
    existing = str(row[0])
    if name and existing.lower() == name.lower():
        return f"a label class named {existing!r} exists"
    return f"hotkey {hotkey!r} is used by {existing!r}"
