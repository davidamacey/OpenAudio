"""SQL for model versions, analysis runs and the re-run rule (plan 3.2, BE C3).

A successful run becomes the current run of its (recording, kind, search); in the same transaction the
previous current run's model-made annotations are deleted, while rows a person made or edited stay.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Text, cast, delete, exists, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.enums import Layer, ModelTask, RunStatus, Source
from app.db.models import (
    AnalysisRun,
    Annotation,
    AudioFeatures,
    AudioWindow,
    ModelVersion,
    Recording,
    RecordingMatch,
    RunScores,
    Speaker,
    TranscriptWord,
)


@dataclass(frozen=True)
class SlotOutcome:
    """How the engine ended one part of a job: an analysis slot in its own words (`AnalysisSlotReport`), or
    the speakers or the transcript."""

    slot: str
    state: str  # `done`, `partial`, `skipped` or `failed`
    reason: str | None  # the engine's code, exactly when the state is not `done`


def model_version_id(
    db: Session,
    key: str,
    revision: str,
    task: ModelTask,
    licence: str,
    licence_use: str | None = None,
) -> int:
    """uq_model_versions_model_key (model_key, revision). `licence_use` comes from the engine, whose
    word on both is the newest: it corrects a licence without a new revision. A Python step knows no
    `licence_use` and corrects nothing."""
    db.execute(
        insert(ModelVersion)
        .values(
            model_key=key, revision=revision, task=task, licence=licence, licence_use=licence_use
        )
        .on_conflict_do_nothing(index_elements=["model_key", "revision"])
    )
    found, *known = db.execute(
        select(ModelVersion.id, ModelVersion.licence, ModelVersion.licence_use).where(
            ModelVersion.model_key == key, ModelVersion.revision == revision
        )
    ).one()
    if licence_use is not None and known != [licence, licence_use]:
        db.execute(
            update(ModelVersion)
            .where(ModelVersion.id == found)
            .values(licence=licence, licence_use=licence_use)
        )
    return int(found)


def start_run(
    db: Session,
    *,
    recording_id: int,
    job_id: int | None,
    kind: ModelTask,
    model_version_id: int | None,
    params: dict[str, Any],
    outcome: SlotOutcome | None = None,
    engine_version: str | None = None,
    search_key: str = "",
) -> AnalysisRun:
    """`engine_version` for every run the engine made, `outcome` when it is one of its analysis slots;
    only a slot that did not run may have no model. `search_key` for results that stay beside those of
    another search in the same recording: the same key again replaces them."""
    run = AnalysisRun(
        recording_id=recording_id,
        job_id=job_id,
        kind=kind,
        model_version_id=model_version_id,
        params=params,
        status=RunStatus.running,
        is_current=False,
        engine_version=engine_version,
        search_key=search_key,
    )
    if outcome is not None:
        run.slot = outcome.slot
        run.slot_state = outcome.state
        run.slot_reason = outcome.reason
    db.add(run)
    db.flush()
    return run


def current_run(
    db: Session, recording_id: int, kind: ModelTask, search_key: str = ""
) -> AnalysisRun | None:
    """uq_analysis_runs_current."""
    return db.scalars(
        select(AnalysisRun).where(
            AnalysisRun.recording_id == recording_id,
            AnalysisRun.kind == kind,
            AnalysisRun.search_key == search_key,
            AnalysisRun.is_current,
        )
    ).one_or_none()


def last_reason(db: Session, recording_id: int, kind: ModelTask) -> str | None:
    """Why the newest run of this kind has no result, or a part of one. ix_analysis_runs_recording_id, then
    a sort: by id alone, the planner walks the runs of every recording from the newest."""
    return db.scalar(
        select(AnalysisRun.slot_reason)
        .where(AnalysisRun.recording_id == recording_id, AnalysisRun.kind == kind)
        .order_by(AnalysisRun.started_at.desc(), AnalysisRun.id.desc())
        .limit(1)
    )


def has_complete_run(db: Session, recording_id: int, kind: ModelTask) -> bool:
    """uq_analysis_runs_current. Whether the current result covers the whole recording: all but an engine
    slot that ended `partial`."""
    run = current_run(db, recording_id, kind)
    return run is not None and run.slot_state in (None, "done")


def lock_recording(db: Session, recording_id: int) -> None:
    """One writer of a recording's results at a time (pk_recordings). Take it before the first of them is
    read or written: the results of one run are changed by the next one of another kind (diarization
    moves the emotion marks), so whoever wrote first and locked later would wait for one who waits for
    it. Jobs before recordings. FOR NO KEY UPDATE: rows that only refer to the recording do not wait."""
    db.execute(
        select(Recording.id).where(Recording.id == recording_id).with_for_update(key_share=True)
    )


def lock_recordings(db: Session, recording_ids: Collection[int]) -> None:
    """`lock_recording` for several (pk_recordings), in id order: two transactions that want the same ones
    wait for each other and never both."""
    if recording_ids:
        stmt = select(Recording.id).where(Recording.id.in_(recording_ids)).order_by(Recording.id)
        db.execute(stmt.with_for_update(key_share=True))


def make_current(db: Session, run_id: int) -> list[str]:
    """Retire the previous current run of the same (recording, kind, search) and promote this one. Answers the
    storage keys of the retired run's files: the caller removes them after its commit
    (`storage.base.remove_files`), so a rollback never leaves a row without its file."""
    run = db.scalars(select(AnalysisRun).where(AnalysisRun.id == run_id).with_for_update()).one()
    # Two runs of one recording finishing together take turns: without this both see no current run and
    # the second breaks uq_analysis_runs_current.
    lock_recording(db, run.recording_id)
    previous = db.scalars(
        select(AnalysisRun)
        .where(
            AnalysisRun.recording_id == run.recording_id,
            AnalysisRun.kind == run.kind,
            AnalysisRun.search_key == run.search_key,
            AnalysisRun.is_current,
        )
        .with_for_update()
    ).one_or_none()
    files: list[str] = []
    if previous is not None and previous.id != run.id:
        previous.is_current = False
        db.flush()
        # ix_annotations_run_id
        db.execute(
            delete(Annotation).where(
                Annotation.run_id == previous.id, Annotation.source == Source.model
            )
        )
        # ix_audio_windows_run_id, ix_recording_matches_run_id
        db.execute(delete(AudioWindow).where(AudioWindow.run_id == previous.id))
        db.execute(delete(RecordingMatch).where(RecordingMatch.run_id == previous.id))
        # pk_run_scores
        files += db.scalars(
            delete(RunScores)
            .where(RunScores.run_id == previous.id)
            .returning(RunScores.storage_key)
        )
    if run.kind == ModelTask.diarization:
        # Speakers of any earlier pass, but not one that a kept annotation or word still points at, and
        # never one with a name or a link: what a person typed goes when they say so.
        db.execute(
            delete(Speaker).where(
                Speaker.recording_id == run.recording_id,
                Speaker.run_id != run.id,
                Speaker.display_name.is_(None),
                Speaker.identity_id.is_(None),
                ~exists().where(Annotation.speaker_id == Speaker.id),
                ~exists().where(TranscriptWord.speaker_id == Speaker.id),
            )
        )
    run.is_current = True
    run.status = RunStatus.succeeded
    run.finished_at = datetime.now(UTC)
    db.flush()
    return files


def fail_run(db: Session, run_id: int) -> None:
    db.execute(
        update(AnalysisRun)
        .where(AnalysisRun.id == run_id)
        .values(status=RunStatus.failed, finished_at=datetime.now(UTC))
    )


def add_annotations(db: Session, rows: Sequence[dict[str, Any]]) -> list[int]:
    """Bulk insert; returns the new ids in input order."""
    if not rows:
        return []
    # ORM bulk insert: rows may name different columns (some speech has no speaker), and the ids come
    # back in input order. https://docs.sqlalchemy.org/en/21/orm/queryguide/dml.html
    result = db.scalars(
        insert(Annotation).returning(Annotation.id, sort_by_parameter_order=True), list(rows)
    )
    return [int(r) for r in result]


def of_models(db: Session, recording_id: int, layers: Sequence[Layer]) -> list[Annotation]:
    """Untouched model annotations of these layers. ix_annotations_recording_layer_start."""
    return list(
        db.scalars(
            select(Annotation).where(
                Annotation.recording_id == recording_id,
                Annotation.layer.in_(layers),
                Annotation.source == Source.model,
            )
        )
    )


def words_of(db: Session, annotation_ids: Sequence[int]) -> list[TranscriptWord]:
    """uq_transcript_words_annotation_id_idx."""
    return list(
        db.scalars(select(TranscriptWord).where(TranscriptWord.annotation_id.in_(annotation_ids)))
    )


def turns_of_current(
    db: Session, recording_id: int, layer: Layer = Layer.speaker
) -> list[tuple[float, float, int | None]]:
    """Speaker turns (start, end, speaker id) of the recording, model or edited, in time order.
    ix_annotations_recording_layer_start."""
    rows = db.execute(
        select(Annotation.start_s, Annotation.end_s, Annotation.speaker_id)
        .where(Annotation.recording_id == recording_id, Annotation.layer == layer)
        .order_by(Annotation.start_s, Annotation.id)
    )
    return [(float(a), float(b), s) for a, b, s in rows]


def turns_by_hand(db: Session, recording_id: int) -> list[tuple[float, float, int | None]]:
    """Speaker turns a person made or edited. ix_annotations_recording_layer_start."""
    rows = db.execute(
        select(Annotation.start_s, Annotation.end_s, Annotation.speaker_id)
        .where(
            Annotation.recording_id == recording_id,
            Annotation.layer == Layer.speaker,
            Annotation.source != Source.model,
        )
        .order_by(Annotation.start_s, Annotation.id)
    )
    return [(float(a), float(b), s) for a, b, s in rows]


def upsert_features(db: Session, recording_id: int, run_id: int, values: dict[str, Any]) -> None:
    db.execute(
        insert(AudioFeatures)
        .values(recording_id=recording_id, run_id=run_id, **values)
        .on_conflict_do_update(
            index_elements=[AudioFeatures.recording_id], set_={"run_id": run_id, **values}
        )
    )


def layer_rows(
    db: Session, recording_id: int, layers: Sequence[Layer]
) -> list[tuple[Layer, float, float, str | None, float | None, int | None, dict[str, Any]]]:
    """(layer, start, end, label, confidence, speaker id, attrs) of the recording's rows of these
    layers in time order. ix_annotations_recording_layer_start."""
    rows = db.execute(
        select(
            Annotation.layer,
            Annotation.start_s,
            Annotation.end_s,
            Annotation.label,
            Annotation.confidence,
            Annotation.speaker_id,
            Annotation.attrs,
        )
        .where(Annotation.recording_id == recording_id, Annotation.layer.in_(layers))
        .order_by(Annotation.start_s, Annotation.id)
    )
    return [
        (layer, float(a), float(b), label, conf, spk, dict(attrs or {}))
        for layer, a, b, label, conf, spk, attrs in rows
    ]


def job_has_runs(db: Session, job_id: int) -> bool:
    """ix_analysis_runs_job_id."""
    return (
        db.scalar(select(AnalysisRun.id).where(AnalysisRun.job_id == job_id).limit(1)) is not None
    )


def transaction_id(db: Session) -> str:
    """The id of this transaction, for `was_committed` (PostgreSQL 18 manual, 9.27.9 "Transaction ID and
    Snapshot Information Functions")."""
    return str(db.scalar(select(cast(func.pg_current_xact_id(), Text))))


def was_committed(db: Session, transaction: str) -> bool | None:
    """Whether that transaction is in the database. None: it is still at it, or too long ago to tell."""
    status = db.scalar(text("SELECT pg_xact_status(CAST(:id AS xid8))"), {"id": transaction})
    return {"committed": True, "aborted": False}.get(str(status))
