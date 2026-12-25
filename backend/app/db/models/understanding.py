"""Search windows, quality scores, recording matches and questions (understanding plan 3.2)."""

from __future__ import annotations

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    REAL,
    BigInteger,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, PublicIdMixin, TimestampMixin
from app.db.enums import AskEngine, MatchKind, pg_enum

AUDIO_EMBEDDING_DIM = 960  # laion/clap2-large-audioxl-s1B


class AudioWindow(IdMixin, Base):
    """One embedded stretch of audio (10 s windows, 5 s hop) for search by description."""

    __tablename__ = "audio_windows"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="CASCADE")
    )
    start_s: Mapped[float] = mapped_column(Double)
    end_s: Mapped[float] = mapped_column(Double)
    embedding: Mapped[list[float]] = mapped_column(Vector(AUDIO_EMBEDDING_DIM))

    __table_args__ = (
        CheckConstraint("start_s >= 0 AND start_s < end_s", name="valid_span"),
        # Windows of a recording in time order (similar-to-range averaging).
        Index("ix_audio_windows_recording_id_start_s", "recording_id", "start_s"),
        Index("ix_audio_windows_run_id", "run_id"),
        # GET /search (cosine top k).
        Index(
            "ix_audio_windows_embedding_vchordrq",
            "embedding",
            postgresql_using="vchordrq",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class QualityScore(TimestampMixin, Base):
    __tablename__ = "quality_scores"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE"), primary_key=True
    )
    run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="SET NULL")
    )
    speech_mos: Mapped[float | None] = mapped_column(REAL)
    aes_pq: Mapped[float | None] = mapped_column(REAL)
    aes_pc: Mapped[float | None] = mapped_column(REAL)
    aes_ce: Mapped[float | None] = mapped_column(REAL)
    aes_cu: Mapped[float | None] = mapped_column(REAL)
    speech_s: Mapped[float] = mapped_column(Double, server_default=text("0"))
    # Of the speech score; null when only the sound was rated.
    scorer: Mapped[str | None] = mapped_column(Text)
    windows: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))

    __table_args__ = (
        CheckConstraint(
            "speech_mos IS NULL OR (speech_mos >= 1 AND speech_mos <= 5)", name="mos_range"
        ),
        CheckConstraint("jsonb_array_length(windows) <= 1440", name="windows_bound"),
        Index("ix_quality_scores_run_id", "run_id"),
    )


class RecordingMatch(IdMixin, Base):
    """Audio one recording shares with another (fingerprints); one row per direction."""

    __tablename__ = "recording_matches"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    other_recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="CASCADE")
    )
    kind: Mapped[MatchKind] = mapped_column(pg_enum(MatchKind, "match_kind"))
    start_s: Mapped[float] = mapped_column(Double)
    end_s: Mapped[float] = mapped_column(Double)
    other_start_s: Mapped[float] = mapped_column(Double)
    other_end_s: Mapped[float] = mapped_column(Double)
    score: Mapped[float] = mapped_column(REAL)

    __table_args__ = (
        CheckConstraint("recording_id <> other_recording_id", name="distinct_recordings"),
        UniqueConstraint("recording_id", "other_recording_id", "start_s"),
        # GET /recordings/{id}/matches and duplicate_count.
        Index("ix_recording_matches_recording_id_kind", "recording_id", "kind"),
        Index("ix_recording_matches_other_recording_id", "other_recording_id"),
        Index("ix_recording_matches_run_id", "run_id"),
    )


class RecordingQuestion(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "recording_questions"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("jobs.id", ondelete="SET NULL")
    )
    engine: Mapped[AskEngine] = mapped_column(pg_enum(AskEngine, "ask_engine"))
    model_version_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_versions.id", ondelete="SET NULL")
    )
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)
    start_s: Mapped[float | None] = mapped_column(Double)
    end_s: Mapped[float | None] = mapped_column(Double)

    __table_args__ = (
        CheckConstraint(
            "char_length(question) >= 1 AND char_length(question) <= 2000", name="question_length"
        ),
        # GET /recordings/{id}/questions, newest first, cursor (created_at, id).
        Index(
            "ix_recording_questions_recording_created",
            "recording_id",
            text("created_at DESC"),
            text("id DESC"),
        ),
        Index("ix_recording_questions_job_id", "job_id"),
        Index("ix_recording_questions_model_version_id", "model_version_id"),
    )
