"""Model versions, analysis runs and per-recording audio features (plan 3.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin
from app.db.enums import ModelTask, RunStatus, pg_enum


class ModelVersion(IdMixin, TimestampMixin, Base):
    __tablename__ = "model_versions"

    model_key: Mapped[str] = mapped_column(Text)
    revision: Mapped[str] = mapped_column(Text)
    task: Mapped[ModelTask] = mapped_column(pg_enum(ModelTask, "model_task"))
    licence: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (UniqueConstraint("model_key", "revision"),)


class AnalysisRun(IdMixin, TimestampMixin, Base):
    __tablename__ = "analysis_runs"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("jobs.id", ondelete="SET NULL")
    )
    kind: Mapped[ModelTask] = mapped_column(pg_enum(ModelTask, "model_task"))
    model_version_id: Mapped[int] = mapped_column(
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

    __table_args__ = (
        # Re-run rule: at most one current run per (recording, kind); also the current-run lookup.
        Index(
            "uq_analysis_runs_current",
            "recording_id",
            "kind",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        # Cascade from recordings and the per-recording run history.
        Index("ix_analysis_runs_recording_id", "recording_id"),
        Index("ix_analysis_runs_job_id", "job_id"),
        Index("ix_analysis_runs_model_version_id", "model_version_id"),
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
