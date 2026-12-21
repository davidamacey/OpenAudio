"""The label vocabulary with colours and hotkeys."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.annotations import LabelClass, LabelClassCreate, LabelClassUpdate


def list_classes(db: Session) -> list[LabelClass]:
    raise NotImplementedError


def create_class(db: Session, body: LabelClassCreate) -> LabelClass:
    raise NotImplementedError


def update_class(db: Session, class_id: UUID, body: LabelClassUpdate) -> LabelClass:
    raise NotImplementedError


def delete_class(db: Session, class_id: UUID) -> None:
    raise NotImplementedError
