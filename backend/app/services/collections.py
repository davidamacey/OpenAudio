"""Collections: CRUD, membership, clustering and alignment jobs."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import RequestedVia
from app.schemas.collections import (
    AlignRequest,
    ClusterRequest,
    Collection,
    CollectionCreate,
    CollectionUpdate,
)
from app.schemas.common import Count, Page
from app.schemas.jobs import Job


def list_collections(db: Session, *, cursor: str | None, limit: int) -> Page[Collection]:
    raise NotImplementedError


def create_collection(db: Session, body: CollectionCreate) -> Collection:
    raise NotImplementedError


def get_collection(db: Session, collection_id: UUID) -> Collection:
    raise NotImplementedError


def update_collection(db: Session, collection_id: UUID, body: CollectionUpdate) -> Collection:
    raise NotImplementedError


def delete_collection(db: Session, collection_id: UUID) -> None:
    raise NotImplementedError


def add_recordings(db: Session, collection_id: UUID, ids: list[UUID]) -> Count:
    raise NotImplementedError


def remove_recordings(db: Session, collection_id: UUID, ids: list[UUID]) -> Count:
    raise NotImplementedError


def cluster(db: Session, collection_id: UUID, body: ClusterRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def align(db: Session, collection_id: UUID, body: AlignRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError
