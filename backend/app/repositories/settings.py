"""SQL for the `settings` table (one JSON value per key)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import Setting


def get(db: Session, key: str) -> dict[str, Any] | None:
    """pk_settings."""
    row = db.get(Setting, key)
    return row.value if row is not None else None


def upsert(db: Session, key: str, value: dict[str, Any]) -> None:
    db.execute(
        insert(Setting)
        .values(key=key, value=value)
        .on_conflict_do_update(
            index_elements=[Setting.key], set_={"value": value, "updated_at": func.now()}
        )
    )
