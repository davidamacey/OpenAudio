"""Label vocabulary, annotations (every time region) and transcript words (plan 3.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, PublicIdMixin, TimestampMixin
from app.db.enums import Layer, Source, pg_enum


class LabelClass(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "label_classes"

    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    color_index: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    hotkey: Mapped[str | None] = mapped_column(String(1), unique=True)

    __table_args__ = (Index("uq_label_classes_lower_name", func.lower(text("name")), unique=True),)


class Annotation(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "annotations"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    layer: Mapped[Layer] = mapped_column(pg_enum(Layer, "annotation_layer"))
    run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="SET NULL")
    )
    source: Mapped[Source] = mapped_column(pg_enum(Source, "annotation_source"))
    start_s: Mapped[float] = mapped_column(Double)
    end_s: Mapped[float] = mapped_column(Double)
    label: Mapped[str | None] = mapped_column(Text)
    label_class_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("label_classes.id", ondelete="SET NULL")
    )
    speaker_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("speakers.id", ondelete="SET NULL")
    )
    confidence: Mapped[float | None] = mapped_column(REAL)
    attrs: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    edited_by: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("start_s >= 0 AND start_s < end_s", name="valid_span"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="confidence_range"
        ),
        # GET /recordings/{id}/annotations?layer, time order, cursor (start_s, id); re-run deletes.
        Index("ix_annotations_recording_layer_start", "recording_id", "layer", "start_s", "id"),
        Index("ix_annotations_run_id", "run_id"),
        Index("ix_annotations_speaker_id", "speaker_id"),
        Index("ix_annotations_label_class_id", "label_class_id"),
        # GET /review: low-confidence model rows of a layer, cursor (confidence, id).
        Index(
            "ix_annotations_review",
            "layer",
            "confidence",
            "id",
            postgresql_where=text("source = 'model'"),
        ),
        # Label search (trigram ILIKE).
        Index(
            "ix_annotations_label_trgm",
            "label",
            postgresql_using="gin",
            postgresql_ops={"label": "gin_trgm_ops"},
        ),
    )


class TranscriptWord(IdMixin, Base):
    __tablename__ = "transcript_words"

    annotation_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("annotations.id", ondelete="CASCADE")
    )
    idx: Mapped[int] = mapped_column(Integer)
    start_s: Mapped[float] = mapped_column(Double)
    end_s: Mapped[float] = mapped_column(Double)
    word: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float | None] = mapped_column(REAL)
    speaker_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("speakers.id", ondelete="SET NULL")
    )

    __table_args__ = (
        # Words of a transcript segment in order.
        UniqueConstraint("annotation_id", "idx"),
        Index("ix_transcript_words_speaker_id", "speaker_id"),
    )
