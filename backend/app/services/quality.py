"""Quality scores of a recording and, for a derived one, of its parent with the change."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.models import QualityScore as QualityRow
from app.repositories import quality as repo
from app.schemas.understanding import (
    Aesthetics,
    QualityDelta,
    QualityScore,
    QualityWindow,
    RecordingQuality,
)
from app.services.recordings import get_row


def _wire(row: QualityRow | None) -> QualityScore | None:
    if row is None:
        return None
    axes = (row.aes_pq, row.aes_pc, row.aes_ce, row.aes_cu)
    return QualityScore(
        speech_mos=row.speech_mos,
        aesthetics=None
        if all(v is None for v in axes)
        else Aesthetics(pq=row.aes_pq, pc=row.aes_pc, ce=row.aes_ce, cu=row.aes_cu),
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
    delta = None
    if current is not None and parent is not None:
        delta = QualityDelta(
            speech_mos=_diff(current.speech_mos, parent.speech_mos),
            aes_pq=_diff(current.aes_pq, parent.aes_pq),
        )
    return RecordingQuality(current=_wire(current), parent=_wire(parent), delta=delta)
