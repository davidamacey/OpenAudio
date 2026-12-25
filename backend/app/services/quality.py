"""Quality scores of a recording and, for a derived one, of its parent with the change."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import ModelTask
from app.db.models import ModelVersion
from app.db.models import QualityScore as QualityRow
from app.engine.reasons import off_in_words
from app.repositories import analysis as analysis_repo
from app.repositories import quality as repo
from app.schemas.understanding import (
    Aesthetics,
    QualityDelta,
    QualityScore,
    QualityWindow,
    RecordingQuality,
)
from app.services.recordings import get_row


def _aesthetics(row: QualityRow, model: ModelVersion | None) -> Aesthetics | None:
    if all(v is None for v in (row.aes_pq, row.aes_pc, row.aes_ce, row.aes_cu)):
        return None
    made_by: dict[str, str | None] = {}
    if model is not None:
        made_by = {
            "model": model.model_key,
            "revision": model.revision,
            "licence": model.licence,
            "licence_use": model.licence_use,
        }
    return Aesthetics(pq=row.aes_pq, pc=row.aes_pc, ce=row.aes_ce, cu=row.aes_cu, **made_by)


def _wire(row: QualityRow | None, model: ModelVersion | None) -> QualityScore | None:
    if row is None:
        return None
    return QualityScore(
        speech_mos=row.speech_mos,
        aesthetics=_aesthetics(row, model),
        speech_s=row.speech_s,
        scorer=row.scorer,
        scored_at=row.updated_at,
        windows=[QualityWindow.model_validate(w) for w in row.windows],
    )


def _diff(a: float | None, b: float | None) -> float | None:
    return round(a - b, 3) if a is not None and b is not None else None


def recording_quality(db: Session, recording_id: UUID) -> RecordingQuality:
    rec = get_row(db, recording_id)
    current = repo.of(db, rec.id)
    parent = repo.of(db, rec.parent_id) if rec.parent_id is not None else None
    models = repo.sound_models(db, [i for i in (rec.id, rec.parent_id) if i is not None])
    model, parent_model = models.get(rec.id), models.get(rec.parent_id or 0)
    delta = None
    if current is not None and parent is not None:
        delta = QualityDelta(
            speech_mos=_diff(current.speech_mos, parent.speech_mos),
            # Ratings of two models, or of two ways to run one, are not a change of the sound.
            aes_pq=_diff(current.aes_pq, parent.aes_pq) if model is parent_model else None,
        )
    reason = analysis_repo.last_reason(db, rec.id, ModelTask.sound_quality)
    return RecordingQuality(
        current=_wire(current, model),
        parent=_wire(parent, parent_model),
        delta=delta,
        sound_quality_reason=reason and off_in_words(ModelTask.sound_quality, reason),
    )
