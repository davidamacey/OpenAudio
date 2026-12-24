"""Labels (A10): list, create, edit, split, merge, bulk edit, review queue, search, transcript and
import. A person's change to a model row marks it `model_edited`, so a re-run keeps it (BE missing 2)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, BinaryIO
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, Invalid, NotFound, TooLarge
from app.db.enums import Layer, Source
from app.db.models import Annotation, Recording, TranscriptWord
from app.labels import formats
from app.repositories import labels as repo
from app.repositories import recordings as rec_repo
from app.repositories import speakers as speakers_repo
from app.repositories.paging import (
    decode_cursor,
    decode_keyed_cursor,
    encode_cursor,
    encode_keyed_cursor,
    split_page,
)
from app.schemas import annotations as wire
from app.schemas.common import Page, Ref
from app.services.recordings import get_row as get_recording_row

EDITOR = "local"
MAX_IMPORT_BYTES = 10 * 1024 * 1024
EPS = 1e-6


# ---- serialisation -------------------------------------------------------------------------------


def to_wire(db: Session, rows: Sequence[Annotation]) -> list[wire.Annotation]:
    recs = speakers_repo.recording_refs(db, [r.recording_id for r in rows])
    speakers = repo.speaker_public_ids(db, [r.speaker_id for r in rows if r.speaker_id])
    classes = repo.class_public_ids(db, [r.label_class_id for r in rows if r.label_class_id])
    sources = repo.run_sources(db, [r.run_id for r in rows if r.run_id])
    of = {r.id: sources.get(r.run_id) if r.run_id else None for r in rows}
    return [
        wire.Annotation(
            id=r.public_id,
            recording_id=recs[r.recording_id][0],
            layer=r.layer,
            source=r.source,
            start_s=r.start_s,
            end_s=r.end_s,
            label=r.label,
            label_class_id=classes.get(r.label_class_id) if r.label_class_id else None,
            speaker_id=speakers.get(r.speaker_id) if r.speaker_id else None,
            confidence=r.confidence,
            attrs=r.attrs,
            model_key=source.model_key if (source := of[r.id]) else None,
            approximate=source.approximate if source else False,
            edited_at=r.edited_at,
            edited_by=r.edited_by,
            created_at=r.created_at,
        )
        for r in rows
    ]


def _review_items(db: Session, rows: Sequence[Annotation]) -> list[wire.ReviewItem]:
    recs = speakers_repo.recording_refs(db, [r.recording_id for r in rows])
    return [
        wire.ReviewItem(
            annotation=a, recording=Ref(id=recs[r.recording_id][0], name=recs[r.recording_id][1])
        )
        for r, a in zip(rows, to_wire(db, rows), strict=True)
    ]


# ---- helpers -------------------------------------------------------------------------------------


def _row(db: Session, annotation_id: UUID, *, for_update: bool = True) -> Annotation:
    ann = repo.by_public_id(db, annotation_id, for_update=for_update)
    if ann is None:
        raise NotFound("annotation not found")
    return ann


def _touch(ann: Annotation) -> None:
    if ann.source == Source.model:
        ann.source = Source.model_edited
    ann.edited_at = datetime.now(UTC)
    ann.edited_by = EDITOR


def _check_span(rec: Recording, start: float, end: float) -> None:
    if end <= start + EPS:
        raise Invalid("end_s must be after start_s")
    if rec.duration_s is not None and end > rec.duration_s + 0.05:
        raise Invalid(f"end_s is past the end of the recording ({rec.duration_s:.2f} s)")


def _speaker_id(db: Session, rec: Recording, public_id: UUID | None) -> int | None:
    if public_id is None:
        return None
    from app.repositories import speakers as speakers_repo

    spk = speakers_repo.by_public_id(db, public_id)
    if spk is None or spk.recording_id != rec.id:
        raise Invalid("the speaker is not on this recording")
    return spk.id


def _class_id(db: Session, public_id: UUID | None) -> tuple[int | None, str | None]:
    if public_id is None:
        return None, None
    cls = repo.class_by_public_id(db, public_id)
    if cls is None:
        raise Invalid("label class not found")
    return cls.id, cls.name


# ---- reads ---------------------------------------------------------------------------------------


def list_annotations(
    db: Session, recording_id: UUID, *, layer: Layer | None, cursor: str | None, limit: int
) -> Page[wire.Annotation]:
    rec = get_recording_row(db, recording_id)
    after = decode_keyed_cursor(cursor)
    rows, more = split_page(
        repo.list_page(db, rec.id, layer=layer, after=after, limit=limit),
        limit,
    )
    return Page(items=to_wire(db, rows), next_cursor=_time_cursor(rows, more))


def _time_cursor(rows: list[Annotation], more: bool) -> str | None:
    return encode_keyed_cursor(rows[-1].public_id, rows[-1].start_s) if more else None


def transcript(
    db: Session, recording_id: UUID, *, cursor: str | None, limit: int
) -> Page[wire.TranscriptSegment]:
    rec = get_recording_row(db, recording_id)
    after = decode_keyed_cursor(cursor)
    rows, more = split_page(
        repo.list_page(
            db,
            rec.id,
            layer=Layer.transcript,
            after=after,
            limit=limit,
        ),
        limit,
    )
    words = repo.words_of(db, [r.id for r in rows])
    speakers = repo.speaker_public_ids(
        db, [w.speaker_id for ws in words.values() for w in ws if w.speaker_id]
    )
    items = [
        wire.TranscriptSegment(
            annotation=a,
            words=[
                wire.Word(
                    idx=w.idx,
                    start_s=w.start_s,
                    end_s=w.end_s,
                    word=w.word,
                    confidence=w.confidence,
                    speaker_id=speakers.get(w.speaker_id) if w.speaker_id else None,
                )
                for w in words.get(r.id, [])
            ],
        )
        for r, a in zip(rows, to_wire(db, rows), strict=True)
    ]
    return Page(items=items, next_cursor=_time_cursor(rows, more))


def review(
    db: Session, *, layer: Layer | None, max_confidence: float, cursor: str | None, limit: int
) -> Page[wire.ReviewItem]:
    after = decode_cursor(cursor)
    rows, more = split_page(
        repo.review_page(
            db,
            layer=layer,
            max_confidence=max_confidence,
            after=after,
            limit=limit,
        ),
        limit,
    )
    nxt = encode_cursor(rows[-1].public_id) if more else None
    return Page(items=_review_items(db, rows), next_cursor=nxt)


def search(
    db: Session, q: str, *, layer: Layer | None, cursor: str | None, limit: int
) -> Page[wire.ReviewItem]:
    """Label search (A14): trigram-indexed ILIKE with the input escaped."""
    after = decode_cursor(cursor)
    rows, more = split_page(
        repo.search_page(db, q.strip(), layer=layer, after=after, limit=limit),
        limit,
    )
    nxt = encode_cursor(rows[-1].public_id) if more else None
    return Page(items=_review_items(db, rows), next_cursor=nxt)


# ---- writes --------------------------------------------------------------------------------------


def create_annotation(
    db: Session, recording_id: UUID, body: wire.AnnotationCreate
) -> wire.Annotation:
    rec = get_recording_row(db, recording_id)
    _check_span(rec, body.start_s, body.end_s)
    class_id, class_name = _class_id(db, body.label_class_id)
    ann = Annotation(
        recording_id=rec.id,
        layer=body.layer,
        source=Source.human,
        start_s=body.start_s,
        end_s=body.end_s,
        label=body.label if body.label is not None else class_name,
        label_class_id=class_id,
        speaker_id=_speaker_id(db, rec, body.speaker_id),
        attrs=body.attrs,
        edited_at=datetime.now(UTC),
        edited_by=EDITOR,
    )
    db.add(ann)
    db.commit()
    return to_wire(db, [ann])[0]


def update_annotation(
    db: Session, annotation_id: UUID, body: wire.AnnotationUpdate
) -> wire.Annotation:
    ann = _row(db, annotation_id)
    rec = rec_repo.by_id(db, ann.recording_id)
    assert rec is not None
    fields = body.model_fields_set
    start = body.start_s if "start_s" in fields and body.start_s is not None else ann.start_s
    end = body.end_s if "end_s" in fields and body.end_s is not None else ann.end_s
    _check_span(rec, start, end)
    ann.start_s, ann.end_s = start, end
    if "layer" in fields and body.layer is not None:
        ann.layer = body.layer
    if "label" in fields:
        ann.label = body.label
    if "label_class_id" in fields:
        ann.label_class_id, class_name = _class_id(db, body.label_class_id)
        if class_name and "label" not in fields:
            ann.label = class_name
    if "speaker_id" in fields:
        ann.speaker_id = _speaker_id(db, rec, body.speaker_id)
    if "attrs" in fields and body.attrs is not None:
        ann.attrs = body.attrs
    _touch(ann)
    db.commit()
    return to_wire(db, [ann])[0]


def delete_annotation(db: Session, annotation_id: UUID) -> None:
    db.delete(_row(db, annotation_id))
    db.commit()


def split_annotation(db: Session, annotation_id: UUID, at_s: float) -> list[wire.Annotation]:
    ann = _row(db, annotation_id)
    if not ann.start_s + EPS < at_s < ann.end_s - EPS:
        raise Invalid(f"split point must be inside {ann.start_s:.3f}-{ann.end_s:.3f} s")
    second = Annotation(
        recording_id=ann.recording_id,
        layer=ann.layer,
        run_id=ann.run_id,
        source=ann.source,
        start_s=at_s,
        end_s=ann.end_s,
        label=ann.label,
        label_class_id=ann.label_class_id,
        speaker_id=ann.speaker_id,
        confidence=ann.confidence,
        attrs=dict(ann.attrs),
    )
    ann.end_s = at_s
    _touch(ann)
    _touch(second)
    db.add(second)
    db.flush()
    if ann.layer == Layer.transcript:
        _split_words(db, ann, second, at_s)
    db.commit()
    return to_wire(db, [ann, second])


def _split_words(db: Session, first: Annotation, second: Annotation, at_s: float) -> None:
    words = repo.words_of(db, [first.id]).get(first.id, [])
    left = [w for w in words if (w.start_s + w.end_s) / 2 < at_s]
    right = [w for w in words if (w.start_s + w.end_s) / 2 >= at_s]
    repo.delete_words(db, [first.id])
    _write_words(db, first.id, left)
    _write_words(db, second.id, right)
    first.label = " ".join(w.word for w in left) or first.label
    second.label = " ".join(w.word for w in right) or second.label


def _write_words(db: Session, annotation_id: int, words: Sequence[TranscriptWord]) -> None:
    for idx, w in enumerate(words):
        db.add(
            TranscriptWord(
                annotation_id=annotation_id,
                idx=idx,
                start_s=w.start_s,
                end_s=w.end_s,
                word=w.word,
                confidence=w.confidence,
                speaker_id=w.speaker_id,
            )
        )
    db.flush()


def merge_annotations(db: Session, ids: list[UUID]) -> wire.Annotation:
    rows = repo.by_public_ids(db, list(dict.fromkeys(ids)), for_update=True)
    if len(rows) != len(set(ids)):
        raise NotFound("some annotations were not found")
    if len({(r.recording_id, r.layer) for r in rows}) != 1:
        raise Invalid("only annotations of one recording and one layer can be merged")
    keep, rest = rows[0], rows[1:]
    if keep.layer == Layer.transcript:
        words = repo.words_of(db, [r.id for r in rows])
        merged = [w for r in rows for w in words.get(r.id, [])]
        detached = [
            TranscriptWord(
                annotation_id=keep.id,
                idx=0,
                start_s=w.start_s,
                end_s=w.end_s,
                word=w.word,
                confidence=w.confidence,
                speaker_id=w.speaker_id,
            )
            for w in sorted(merged, key=lambda w: w.start_s)
        ]
        repo.delete_words(db, [r.id for r in rows])
        _write_words(db, keep.id, detached)
        keep.label = " ".join(r.label or "" for r in rows).strip()
    keep.start_s = min(r.start_s for r in rows)
    keep.end_s = max(r.end_s for r in rows)
    if any(r.source != Source.human for r in rows) and keep.source == Source.human:
        keep.source = Source.model_edited
    _touch(keep)
    for r in rest:
        db.delete(r)
    db.commit()
    return to_wire(db, [keep])[0]


def bulk(db: Session, body: wire.BulkRequest) -> wire.BulkResult:
    rows = repo.by_public_ids(db, list(dict.fromkeys(body.ids)), for_update=True)
    if len(rows) != len(set(body.ids)):
        raise NotFound("some annotations were not found")
    ids = [r.id for r in rows]
    if body.delete:
        count = repo.bulk_delete(db, ids)
        db.commit()
        return wire.BulkResult(count=count)
    now = datetime.now(UTC)
    if body.accept:
        for r in rows:
            if r.source == Source.model:
                r.source = Source.model_edited
            r.edited_at, r.edited_by = now, EDITOR
        db.commit()
        return wire.BulkResult(count=len(rows))
    assert body.set is not None
    fields = body.set.model_fields_set
    values: dict[str, Any] = {}
    if "label" in fields:
        values["label"] = body.set.label
    if "layer" in fields and body.set.layer is not None:
        values["layer"] = body.set.layer
    if "label_class_id" in fields:
        class_id, class_name = _class_id(db, body.set.label_class_id)
        values["label_class_id"] = class_id
        if class_name and "label" not in fields:
            values["label"] = class_name
    if "speaker_id" in fields:
        recs = {r.recording_id for r in rows}
        if body.set.speaker_id is not None and len(recs) != 1:
            raise Invalid("a speaker can only be set on annotations of one recording")
        rec = rec_repo.by_id(db, rows[0].recording_id)
        assert rec is not None
        values["speaker_id"] = _speaker_id(db, rec, body.set.speaker_id)
    if not values:
        raise Invalid("set at least one field")
    for r in rows:
        for key, value in values.items():
            setattr(r, key, value)
        _touch(r)
    db.commit()
    return wire.BulkResult(count=len(rows))


def import_labels(
    db: Session, recording_id: UUID, fileobj: BinaryIO, fmt: wire.LabelFormat, layer: Layer
) -> wire.LabelImportResult:
    rec = get_recording_row(db, recording_id)
    raw = fileobj.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        raise TooLarge("label files are limited to 10 MB")
    try:
        items = formats.parse(fmt, raw.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise Invalid(f"could not read the {fmt} file: {exc}") from exc
    now = datetime.now(UTC)
    for item in items:
        if rec.duration_s is not None and item.start_s >= rec.duration_s:
            raise Invalid(f"a label starts at {item.start_s:.2f} s, after the recording ends")
    for item in items:
        db.add(
            Annotation(
                recording_id=rec.id,
                layer=item.layer or layer,
                source=Source.human,
                start_s=item.start_s,
                end_s=min(item.end_s, rec.duration_s) if rec.duration_s else item.end_s,
                label=item.label,
                confidence=item.confidence,
                attrs=item.attrs,
                edited_at=now,
                edited_by=EDITOR,
            )
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("the labels break a rule of the database (times or confidence)") from exc
    return wire.LabelImportResult(imported=len(items), format=fmt)
