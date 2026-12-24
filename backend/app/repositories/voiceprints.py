"""SQL for the space of voiceprints (`app.analysis.voice_space`): whose may be compared, and which
recordings have some of another model than the newest."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import ColumnElement, and_, exists, func, select, tuple_
from sqlalchemy.orm import Session

from app.analysis.voice_space import partners
from app.db.enums import ModelTask, RecordingStatus
from app.db.models import AnalysisRun, ModelVersion, Recording, Speaker


def of_speakers(db: Session, speaker_ids: Sequence[int]) -> dict[int, int]:
    """pk_speakers and pk_analysis_runs: the space of each speaker's voiceprint."""
    if not speaker_ids:
        return {}
    rows = db.execute(
        select(Speaker.id, AnalysisRun.model_version_id)
        .join(AnalysisRun, AnalysisRun.id == Speaker.run_id)
        .where(Speaker.id.in_(set(speaker_ids)), AnalysisRun.model_version_id.is_not(None))
    )
    return {int(speaker): int(space) for speaker, space in rows if space is not None}


def comparable(db: Session, space_id: int) -> list[int]:
    """The space itself, and those listed as compatible with it. pk_model_versions and
    uq_model_versions_model_key."""
    version = db.get_one(ModelVersion, space_id)
    others = partners((version.model_key, version.revision))
    if not others:
        return [space_id]
    found = db.scalars(
        select(ModelVersion.id).where(
            tuple_(ModelVersion.model_key, ModelVersion.revision).in_(sorted(others))
        )
    )
    return [space_id, *found]


def newest_of_identity(db: Session, identity_id: int) -> int | None:
    """ix_speakers_identity_id: the space of the person's last analysed voiceprint."""
    return db.scalar(
        select(AnalysisRun.model_version_id)
        .join(Speaker, Speaker.run_id == AnalysisRun.id)
        .where(Speaker.identity_id == identity_id, Speaker.embedding.is_not(None))
        .order_by(Speaker.id.desc())
        .limit(1)
    )


def newest(db: Session, *, by_engine: bool) -> int | None:
    """ix_analysis_runs_current_diarization: the space of the last diarization there is, or of the last
    the engine made."""
    stmt = select(AnalysisRun.model_version_id).where(
        AnalysisRun.is_current, AnalysisRun.kind == ModelTask.diarization
    )
    if by_engine:
        stmt = stmt.where(AnalysisRun.engine_version.is_not(None))
    return db.scalar(stmt.order_by(AnalysisRun.id.desc()).limit(1))


def _outside(spaces: Sequence[int]) -> ColumnElement[bool]:
    """Recordings that are ready and have a voiceprint of none of `spaces`."""
    return and_(
        AnalysisRun.is_current,
        AnalysisRun.kind == ModelTask.diarization,
        AnalysisRun.model_version_id.not_in(spaces),
        Recording.status == RecordingStatus.ready,
        exists().where(Speaker.run_id == AnalysisRun.id, Speaker.embedding.is_not(None)),
    )


def count_outside(db: Session, spaces: Sequence[int]) -> int:
    """ix_analysis_runs_current_diarization, ix_speakers_run_id and pk_recordings."""
    stmt = (
        select(func.count())
        .select_from(AnalysisRun)
        .join(Recording, Recording.id == AnalysisRun.recording_id)
    )
    return db.scalar(stmt.where(_outside(spaces))) or 0


def recordings_outside(db: Session, spaces: Sequence[int]) -> list[int]:
    """The recordings `count_outside` counts, by the same indexes."""
    stmt = select(Recording.id).join(AnalysisRun, Recording.id == AnalysisRun.recording_id)
    return list(db.scalars(stmt.where(_outside(spaces)).order_by(Recording.id)))
