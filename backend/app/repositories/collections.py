"""SQL for collections. Each query names the index it uses."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import Collection
from app.repositories.paging import cursor_row


def by_public_id(db: Session, public_id: UUID) -> Collection | None:
    """uq_collections_public_id."""
    return db.scalars(select(Collection).where(Collection.public_id == public_id)).one_or_none()


def name_taken(db: Session, name: str, *, exclude_id: int | None = None) -> bool:
    """uq_collections_lower_name."""
    stmt = select(Collection.id).where(func.lower(Collection.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Collection.id != exclude_id)
    return db.scalars(stmt).first() is not None


def list_page(db: Session, *, after: UUID | None, limit: int) -> list[Collection]:
    """ix_collections_created_at_id."""
    stmt = select(Collection)
    if after is not None:
        created, cid = cursor_row(db, Collection, after, Collection.created_at, Collection.id)
        stmt = stmt.where(
            or_(
                Collection.created_at < created,
                and_(Collection.created_at == created, Collection.id < cid),
            )
        )
    return list(
        db.scalars(
            stmt.order_by(Collection.created_at.desc(), Collection.id.desc()).limit(limit + 1)
        )
    )
