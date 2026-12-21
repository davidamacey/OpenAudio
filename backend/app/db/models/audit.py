"""Append-only audit trail (evidence handling). The baseline adds a trigger that refuses UPDATE,
DELETE and TRUNCATE, so a row once written cannot change. No foreign keys: events outlive objects."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Text, Uuid, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, PublicIdMixin


class AuditEvent(IdMixin, PublicIdMixin, Base):
    __tablename__ = "audit_events"

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    actor: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    object_type: Mapped[str] = mapped_column(Text)
    object_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        # GET /audit, newest first, cursor (occurred_at, id).
        Index("ix_audit_events_occurred_at_id", text("occurred_at DESC"), text("id DESC")),
        # GET /audit?object_id= (the history of one recording, annotation, output ...).
        Index("ix_audit_events_object_id", "object_id", text("occurred_at DESC")),
    )
