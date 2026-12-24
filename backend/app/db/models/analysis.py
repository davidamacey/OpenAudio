"""Model versions, analysis runs, their window scores and per-recording audio features (plan 3.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin
from app.db.enums import ModelTask, RunStatus, pg_enum

# The engine's words (engine-contract/engine.proto, AnalysisSlotReport); a test compares them.
SLOTS = (
    "events",
    "affect",
    "quality",
    "language",
    "audio_embed",
    "sound_spans",
    "delivery",
    "noise",
)
# The speech parts of a job, which end as a slot does. Not in the contract's list: they have no report.
SPEECH_SLOTS = ("diarization", "transcription")
SLOT_STATES = ("done", "partial", "skipped", "failed")
# Codes a newer engine may add to: stored as it sends them, only their form is checked.
_CODE = "'^[a-z][a-z0-9_-]{0,63}$'"


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ModelVersion(IdMixin, TimestampMixin, Base):
    __tablename__ = "model_versions"

    model_key: Mapped[str] = mapped_column(Text)
    revision: Mapped[str] = mapped_column(Text)
    task: Mapped[ModelTask] = mapped_column(pg_enum(ModelTask, "model_task"))
    licence: Mapped[str | None] = mapped_column(Text)
    # What the licence allows, as the engine says it (`any`, `non-commercial`, ...).
    licence_use: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("model_key", "revision"),
        CheckConstraint(f"licence_use ~ {_CODE}", name="licence_use_code"),
    )


class AnalysisRun(IdMixin, TimestampMixin, Base):
    __tablename__ = "analysis_runs"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("jobs.id", ondelete="SET NULL")
    )
    kind: Mapped[ModelTask] = mapped_column(pg_enum(ModelTask, "model_task"))
    # Null only for a slot the engine did not run: no model answered.
    model_version_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_versions.id", ondelete="RESTRICT")
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    status: Mapped[RunStatus] = mapped_column(
        pg_enum(RunStatus, "run_status"), server_default=RunStatus.running.value
    )
    is_current: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # How the engine ended this part of a job; null for a run made by a Python step.
    slot: Mapped[str | None] = mapped_column(Text)
    slot_state: Mapped[str | None] = mapped_column(Text)
    slot_reason: Mapped[str | None] = mapped_column(Text)
    # Also of an engine run that is no analysis slot, such as a separation.
    engine_version: Mapped[str | None] = mapped_column(Text)
    # What was searched for, when results of several searches stay side by side; else empty.
    search_key: Mapped[str] = mapped_column(Text, server_default=text("''"))

    __table_args__ = (
        CheckConstraint(_one_of("slot", (*SLOTS, *SPEECH_SLOTS)), name="slot_known"),
        CheckConstraint(_one_of("slot_state", SLOT_STATES), name="slot_state_known"),
        CheckConstraint("(slot IS NULL) = (slot_state IS NULL)", name="slot_has_state"),
        CheckConstraint(
            "slot IS NULL OR engine_version IS NOT NULL", name="slot_has_engine_version"
        ),
        # A reason exactly when something is missing. COALESCE: a null check passes.
        CheckConstraint(
            "(slot_reason IS NOT NULL) = COALESCE(slot_state <> 'done', false)",
            name="slot_reason_when_not_done",
        ),
        CheckConstraint(f"slot_reason ~ {_CODE}", name="slot_reason_code"),
        CheckConstraint(
            "model_version_id IS NOT NULL OR COALESCE(slot_state IN ('skipped', 'failed'), false)",
            name="model_unless_not_run",
        ),
        # A slot without a result never replaces one that has it.
        CheckConstraint(
            "NOT is_current OR COALESCE(slot_state NOT IN ('skipped', 'failed'), true)",
            name="current_has_result",
        ),
        # Re-run rule: at most one current run per (recording, kind, search); also the current-run lookup.
        Index(
            "uq_analysis_runs_current",
            "recording_id",
            "kind",
            "search_key",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        # Cascade from recordings and the per-recording run history.
        Index("ix_analysis_runs_recording_id", "recording_id"),
        Index("ix_analysis_runs_job_id", "job_id"),
        Index("ix_analysis_runs_model_version_id", "model_version_id"),
        # The newest voiceprint space, and the recordings outside it.
        Index(
            "ix_analysis_runs_current_diarization",
            "id",
            postgresql_where=text("is_current AND kind = 'diarization'"),
        ),
    )


class RunScores(Base):
    """Where the scores of every window of a run are: a file (`app.storage.scores`), because megabytes
    in a column would make every backup and every row version heavy."""

    __tablename__ = "run_scores"

    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_runs.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    labels: Mapped[list[str]] = mapped_column(JSONB)  # in the table's order
    # What the engine says of these names and of the rule its events follow (app/analysis/event_rule.py).
    # Null: nothing, so no events may be made from the table.
    declared: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    window_s: Mapped[float] = mapped_column(Double)
    rows: Mapped[int] = mapped_column(Integer)
    # Null: every label of a window. Else the file has only this many, the highest.
    top_k: Mapped[int | None] = mapped_column(Integer)
    encoding: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(BigInteger)

    __table_args__ = (
        CheckConstraint("encoding IN ('f16le', 'f32le')", name="encoding"),
        CheckConstraint("top_k BETWEEN 1 AND jsonb_array_length(labels)", name="top_k"),
        CheckConstraint("jsonb_typeof(declared) = 'object'", name="declared"),
        # The file's layout: app/storage/scores.py.
        CheckConstraint(
            "rows >= 0 AND size_bytes = rows::bigint * (CASE WHEN top_k IS NULL "
            "THEN jsonb_array_length(labels) * CASE encoding WHEN 'f16le' THEN 2 ELSE 4 END "
            "ELSE top_k * (CASE encoding WHEN 'f16le' THEN 2 ELSE 4 END + 2) END + 8)",
            name="size",
        ),
    )


class AudioFeatures(TimestampMixin, Base):
    __tablename__ = "audio_features"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE"), primary_key=True
    )
    run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="SET NULL")
    )
    loudness_lufs: Mapped[float | None] = mapped_column(Double)
    true_peak_dbtp: Mapped[float | None] = mapped_column(Double)
    loudness_range_lu: Mapped[float | None] = mapped_column(Double)
    bpm: Mapped[float | None] = mapped_column(Double)
    key: Mapped[str | None] = mapped_column(Text)
    spectral: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    __table_args__ = (Index("ix_audio_features_run_id", "run_id"),)


class RecordingLoudness(Base):
    """How loud a recording is by EBU R 128, from the audio engine, which reads the file on its own rate and
    channels."""

    __tablename__ = "recording_loudness"

    recording_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("recordings.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    integrated_lufs: Mapped[float | None] = mapped_column(Double)  # null: silence
    true_peak_dbtp: Mapped[float | None] = mapped_column(Double)  # null: digital silence
    # The highest true peak of every second: whole dB, one signed byte each, -128 is silence.
    peaks_dbtp: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
