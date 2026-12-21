"""The label vocabulary with colours and one-key hotkeys (BE missing 3)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.db.models import LabelClass as Row
from app.repositories import labels as repo
from app.schemas.annotations import LabelClass, LabelClassCreate, LabelClassUpdate


def _wire(row: Row) -> LabelClass:
    return LabelClass(
        id=row.public_id,
        name=row.name,
        description=row.description,
        color_index=row.color_index,
        hotkey=row.hotkey,
    )


def _row(db: Session, class_id: UUID) -> Row:
    row = repo.class_by_public_id(db, class_id)
    if row is None:
        raise NotFound("label class not found")
    return row


def list_classes(db: Session) -> list[LabelClass]:
    return [_wire(r) for r in repo.classes(db)]


def create_class(db: Session, body: LabelClassCreate) -> LabelClass:
    name = body.name.strip()
    clash = repo.class_conflict(db, name, body.hotkey, None)
    if clash:
        raise Conflict(clash)
    row = Row(
        name=name, description=body.description, color_index=body.color_index, hotkey=body.hotkey
    )
    db.add(row)
    db.commit()
    return _wire(row)


def update_class(db: Session, class_id: UUID, body: LabelClassUpdate) -> LabelClass:
    row = _row(db, class_id)
    fields = body.model_fields_set
    name = body.name.strip() if body.name else None
    hotkey = body.hotkey if "hotkey" in fields else None
    clash = repo.class_conflict(db, name, hotkey, row.id)
    if clash:
        raise Conflict(clash)
    if name:
        row.name = name
    if "description" in fields:
        row.description = body.description
    if body.color_index is not None:
        row.color_index = body.color_index
    if "hotkey" in fields:
        row.hotkey = body.hotkey
    db.commit()
    return _wire(row)


def delete_class(db: Session, class_id: UUID) -> None:
    db.delete(_row(db, class_id))
    db.commit()
