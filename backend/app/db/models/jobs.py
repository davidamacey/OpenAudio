"""Jobs, their outputs and the settings key-value table (plan 3.2)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    REAL,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, PublicIdMixin, TimestampMixin
from app.db.enums import JobKind, JobStatus, OutputKind, RequestedVia, pg_enum


class Job(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "jobs"

    kind: Mapped[JobKind] = mapped_column(pg_enum(JobKind, "job_kind"))
    status: Mapped[JobStatus] = mapped_column(
        pg_enum(JobStatus, "job_status"), server_default=JobStatus.queued.value
    )
    progress: Mapped[float] = mapped_column(REAL, server_default=text("0"))
    recording_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )
    collection_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("collections.id", ondelete="CASCADE")
    )
    parent_job_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("jobs.id", ondelete="CASCADE")
    )
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    summary: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    celery_id: Mapped[str | None] = mapped_column(Text)
    deliveries: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    requested_via: Mapped[RequestedVia] = mapped_column(
        pg_enum(RequestedVia, "requested_via"), server_default=RequestedVia.ui.value
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        # GET /jobs, newest first, cursor (created_at, id).
        Index("ix_jobs_created_at_id", text("created_at DESC"), text("id DESC")),
        # GET /jobs?status= and the stale-queued reaper.
        Index("ix_jobs_status_created_at", "status", "created_at"),
        # GET /jobs?recording= and a recording's jobs tab.
        Index("ix_jobs_recording_created_at", "recording_id", text("created_at DESC")),
        # Steps of a chain or a batch, in creation order (a batch's next wave: ORDER BY id LIMIT).
        Index("ix_jobs_parent_job_id_id", "parent_job_id", "id"),
        Index("ix_jobs_collection_id", "collection_id"),
    )


class JobOutput(IdMixin, PublicIdMixin, TimestampMixin, Base):
    __tablename__ = "job_outputs"

    job_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("jobs.id", ondelete="CASCADE"))
    kind: Mapped[OutputKind] = mapped_column(pg_enum(OutputKind, "output_kind"))
    name: Mapped[str] = mapped_column(Text)
    format: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    recording_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("recordings.id", ondelete="CASCADE")
    )

    __table_args__ = (
        Index("ix_job_outputs_job_id", "job_id"),
        Index("ix_job_outputs_recording_id", "recording_id"),
    )


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), onupdate=text("now()")
    )
