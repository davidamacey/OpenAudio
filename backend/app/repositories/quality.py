"""SQL for quality scores: one row per recording, replaced by each scoring run."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import QualityScore


def upsert(db: Session, recording_id: int, run_id: int, values: dict[str, Any]) -> None:
    """pk_quality_scores (recording_id)."""
    db.execute(
        insert(QualityScore)
        .values(recording_id=recording_id, run_id=run_id, **values)
        .on_conflict_do_update(
            index_elements=[QualityScore.recording_id],
            set_={"run_id": run_id, "updated_at": func.now(), **values},
        )
    )


def of(db: Session, recording_id: int) -> QualityScore | None:
    return db.get(QualityScore, recording_id)


def speech_mos(db: Session, recording_ids: Sequence[int]) -> dict[int, float | None]:
    """pk_quality_scores; one query for a page of recordings."""
    if not recording_ids:
        return {}
    rows = db.execute(
        select(QualityScore.recording_id, QualityScore.speech_mos).where(
            QualityScore.recording_id.in_(recording_ids)
        )
    )
    return {int(r): (float(m) if m is not None else None) for r, m in rows}
