"""SQL for the space of voiceprints (`app.analysis.voice_space`): whose may be compared, and which
recordings have some of another model than the newest."""

from __future__ import annotations

from collections.abc import Sequence

from pgvector.sqlalchemy import avg
from sqlalchemy import ColumnElement, and_, exists, func, select, tuple_, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from app.analysis.voice_space import listed, partners
from app.db.enums import ModelTask, RecordingStatus
from app.db.models import AnalysisRun, Identity, ModelVersion, Recording, Speaker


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


def _compatible(db: Session) -> list[tuple[int, int]]:
    """Every pair of different spaces listed as compatible, both ways round. uq_model_versions_model_key."""
    if not (names := listed()):
        return []
    rows = db.execute(
        select(ModelVersion.id, ModelVersion.model_key, ModelVersion.revision).where(
            tuple_(ModelVersion.model_key, ModelVersion.revision).in_(sorted(names))
        )
    )
    ids = {(key, revision): space_id for space_id, key, revision in rows}
    return [(ids[one], ids[other]) for one in ids for other in partners(one) if other in ids]


def write_centroids(db: Session, identity_ids: Sequence[int]) -> None:
    """ix_speakers_identity_id, pk_analysis_runs and pk_identities. For each of these people the mean of the
    voiceprints that may stand beside the one of the newest analysis, each of the same weight, together with
    the space of that one; both null for somebody without a voiceprint. One statement, which always writes
    both. The caller has the people locked (`speakers.lock_identities`) in an earlier statement: this one
    sees what was committed before it began."""
    has_one = and_(Speaker.embedding.is_not(None), AnalysisRun.model_version_id.is_not(None))
    newest_one = (
        select(Speaker.identity_id, AnalysisRun.model_version_id.label("space"))
        .join(AnalysisRun, AnalysisRun.id == Speaker.run_id)
        .where(Speaker.identity_id.in_(identity_ids), has_one)
        .order_by(Speaker.identity_id, Speaker.run_id.desc())
        .ext(distinct_on(Speaker.identity_id))
        .subquery()
    )
    alike = AnalysisRun.model_version_id == newest_one.c.space
    if pairs := _compatible(db):
        alike |= tuple_(newest_one.c.space, AnalysisRun.model_version_id).in_(pairs)
    unit = func.l2_normalize(Speaker.embedding, type_=Speaker.embedding.type)
    mean = (
        select(
            newest_one.c.identity_id,
            newest_one.c.space,
            func.l2_normalize(avg(unit), type_=Speaker.embedding.type).label("centroid"),
        )
        .join(Speaker, Speaker.identity_id == newest_one.c.identity_id)
        .join(AnalysisRun, AnalysisRun.id == Speaker.run_id)
        .where(has_one, alike)
        .group_by(newest_one.c.identity_id, newest_one.c.space)
        .subquery()
    )
    person = aliased(Identity)
    known = (
        select(person.id, mean.c.centroid, mean.c.space)
        .outerjoin(mean, mean.c.identity_id == person.id)
        .where(person.id.in_(identity_ids))
        .subquery()
    )
    db.execute(
        update(Identity)
        .where(Identity.id == known.c.id)
        .values(centroid=known.c.centroid, voice_space_id=known.c.space),
        execution_options={"synchronize_session": "fetch"},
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
    """Recordings that are ready, were last analysed by a model of none of `spaces`, and have a voiceprint:
    of that analysis, or of an earlier one by a speaker who was kept."""
    return and_(
        AnalysisRun.is_current,
        AnalysisRun.kind == ModelTask.diarization,
        AnalysisRun.model_version_id.not_in(spaces),
        Recording.status == RecordingStatus.ready,
        exists().where(
            Speaker.recording_id == AnalysisRun.recording_id, Speaker.embedding.is_not(None)
        ),
    )


def count_outside(db: Session, spaces: Sequence[int]) -> int:
    """ix_analysis_runs_current_diarization, uq_speakers_recording_id and pk_recordings."""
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
