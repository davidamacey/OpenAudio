"""Identities: people across recordings."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.common import Page
from app.schemas.speakers import Appearance, Identity, IdentityCreate, IdentityMerge, IdentityUpdate


def list_identities(
    db: Session, *, q: str | None, cursor: str | None, limit: int
) -> Page[Identity]:
    raise NotImplementedError


def create_identity(db: Session, body: IdentityCreate) -> Identity:
    raise NotImplementedError


def get_identity(db: Session, identity_id: UUID) -> Identity:
    raise NotImplementedError


def update_identity(db: Session, identity_id: UUID, body: IdentityUpdate) -> Identity:
    raise NotImplementedError


def delete_identity(db: Session, identity_id: UUID) -> None:
    raise NotImplementedError


def merge_identities(db: Session, identity_id: UUID, body: IdentityMerge) -> Identity:
    raise NotImplementedError


def appearances(
    db: Session, identity_id: UUID, *, cursor: str | None, limit: int
) -> Page[Appearance]:
    raise NotImplementedError
