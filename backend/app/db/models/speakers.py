"""Per-recording speakers and cross-recording identities (plan 3.2)."""

from __future__ import annotations

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Double,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, PublicIdMixin, TimestampMixin

EMBEDDING_DIM = 256

# vchordrq with the default options (`lists = []`, no partitions), the documented choice under 100k rows;
# `vchordrq.probes` stays unset for such an index (https://vchord.pgsty.com/docs/vchord/usage/indexing/).


class Identity(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "identities"

    name: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    centroid: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    # The model whose voiceprints the centroid is the mean of (`app.analysis.voice_space`). Kept here,
    # because the speakers it was made of may be analysed again or deleted.
    voice_space_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("model_versions.id", ondelete="RESTRICT")
    )
    verified: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))

    __table_args__ = (
        CheckConstraint("(centroid IS NULL) = (voice_space_id IS NULL)", name="centroid_has_space"),
        Index("uq_identities_lower_name", func.lower(text("name")), unique=True),
        Index("ix_identities_voice_space_id", "voice_space_id"),
        # GET /identities, newest first, cursor (created_at, id).
        Index("ix_identities_created_at_id", text("created_at DESC"), text("id DESC")),
        # Speaker match against identities (cosine).
        Index(
            "ix_identities_centroid_vchordrq",
            "centroid",
            postgresql_using="vchordrq",
            postgresql_ops={"centroid": "vector_cosine_ops"},
        ),
    )


class Speaker(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "speakers"

    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="CASCADE")
    )
    local_label: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str | None] = mapped_column(Text)
    identity_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("identities.id", ondelete="SET NULL")
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    speech_s: Mapped[float] = mapped_column(Double, server_default=text("0"))
    segment_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    voice_stats: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    __table_args__ = (
        # Speakers of a recording in label order; also the per-run uniqueness.
        UniqueConstraint("recording_id", "run_id", "local_label"),
        Index("ix_speakers_run_id", "run_id"),
        # Appearances of an identity.
        Index("ix_speakers_identity_id", "identity_id"),
        # GET /speakers/{id}/matches (cosine top N).
        Index(
            "ix_speakers_embedding_vchordrq",
            "embedding",
            postgresql_using="vchordrq",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
