"""SQL for quality scores: one row per recording. Its speech score is replaced by each `quality` run, its
four ratings of the sound by each current `sound_quality` run, and neither touches the other's."""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.enums import ModelTask
from app.db.models import AnalysisRun, ModelVersion, QualityScore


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


def upsert_sound(db: Session, recording_id: int, scores: Mapping[str, float]) -> None:
    """The ratings of the recording's current `sound_quality` run. pk_quality_scores."""
    values = {
        "aes_pq": scores["production_quality"],
        "aes_pc": scores["complexity"],
        "aes_ce": scores["enjoyment"],
        "aes_cu": scores["usefulness"],
    }
    db.execute(
        insert(QualityScore)
        .values(recording_id=recording_id, **values)
        .on_conflict_do_update(
            index_elements=[QualityScore.recording_id],
            set_={"updated_at": func.now(), **values},
        )
    )


def sound_models(db: Session, recording_ids: Collection[int]) -> dict[int, ModelVersion]:
    """The model of each recording's ratings (uq_analysis_runs_current, then pk_model_versions). None for
    ratings of before the audio engine made them, whose run was the speech score's."""
    rows = db.execute(
        select(AnalysisRun.recording_id, ModelVersion)
        .join(ModelVersion, ModelVersion.id == AnalysisRun.model_version_id)
        .where(
            AnalysisRun.recording_id.in_(recording_ids),
            AnalysisRun.kind == ModelTask.sound_quality,
            AnalysisRun.is_current,
        )
    )
    return {found.recording_id: found.ModelVersion for found in rows}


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
