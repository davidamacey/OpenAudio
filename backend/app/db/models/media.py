"""Collections, recordings and their membership (plan 3.2)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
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
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, PublicIdMixin, TimestampMixin
from app.db.enums import Derivation, Origin, RecordingStatus, pg_enum


class Collection(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "collections"

    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        # Collection names are unique regardless of case (create and rename).
        Index("uq_collections_lower_name", func.lower(text("name")), unique=True),
        # GET /collections, newest first, cursor (created_at, id).
        Index("ix_collections_created_at_id", text("created_at DESC"), text("id DESC")),
    )


class Recording(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "recordings"

    parent_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    derivation: Mapped[Derivation] = mapped_column(
        pg_enum(Derivation, "derivation"), server_default=Derivation.original.value
    )
    derived_by_run_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("analysis_runs.id", ondelete="SET NULL", use_alter=True)
    )
    name: Mapped[str] = mapped_column(Text)
    original_filename: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[Origin] = mapped_column(pg_enum(Origin, "origin"))
    source_sha256: Mapped[str] = mapped_column(String(64))
    original_key: Mapped[str | None] = mapped_column(Text)
    canonical_key: Mapped[str | None] = mapped_column(Text)
    peaks_key: Mapped[str | None] = mapped_column(Text)
    container: Mapped[str | None] = mapped_column(Text)
    codec: Mapped[str | None] = mapped_column(Text)
    duration_s: Mapped[float | None] = mapped_column(Double)
    sample_rate: Mapped[int | None] = mapped_column(Integer)
    channels: Mapped[int | None] = mapped_column(SmallInteger)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[RecordingStatus] = mapped_column(
        pg_enum(RecordingStatus, "recording_status"),
        server_default=RecordingStatus.ingesting.value,
    )
    error: Mapped[str | None] = mapped_column(Text)
    fingerprinted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "(parent_id IS NULL) = (derivation = 'original')", name="parent_matches_derivation"
        ),
        # GET /recordings, newest first, cursor (created_at, id).
        Index("ix_recordings_created_at_id", text("created_at DESC"), text("id DESC")),
        # Versions of a recording; cascade delete of children.
        Index("ix_recordings_parent_id", "parent_id"),
        # Upload dedupe: one original per content hash.
        Index(
            "uq_recordings_source_sha256_original",
            "source_sha256",
            unique=True,
            postgresql_where=text("parent_id IS NULL"),
        ),
        # GET /recordings?status=
        Index("ix_recordings_status", "status"),
        # GET /recordings?q= (trigram ILIKE on name).
        Index(
            "ix_recordings_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index("ix_recordings_derived_by_run_id", "derived_by_run_id"),
    )


class CollectionRecording(Base):
    __tablename__ = "collection_recordings"

    collection_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("collections.id", ondelete="CASCADE"), primary_key=True
    )
    recording_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE"), primary_key=True
    )
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        # Collections of a recording; cascade delete from recordings.
        Index("ix_collection_recordings_recording_id", "recording_id"),
    )
