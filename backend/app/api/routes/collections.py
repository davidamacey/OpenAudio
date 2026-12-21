"""Collections: CRUD, membership, speaker clustering and multitrack alignment."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from app.api.deps import Db
from app.db.enums import RequestedVia
from app.schemas.collections import (
    AlignRequest,
    ClusterRequest,
    Collection,
    CollectionCreate,
    CollectionUpdate,
)
from app.schemas.common import Count, IdList, Limit, Page
from app.schemas.jobs import Job
from app.services import collections

router = APIRouter(prefix="/collections", tags=["collections"])


@router.get("")
def list_collections(db: Db, cursor: str | None = None, limit: Limit = 50) -> Page[Collection]:
    return collections.list_collections(db, cursor=cursor, limit=limit)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_collection(db: Db, body: CollectionCreate) -> Collection:
    return collections.create_collection(db, body)


@router.get("/{collection_id}")
def get_collection(db: Db, collection_id: UUID) -> Collection:
    return collections.get_collection(db, collection_id)


@router.patch("/{collection_id}")
def update_collection(db: Db, collection_id: UUID, body: CollectionUpdate) -> Collection:
    return collections.update_collection(db, collection_id, body)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_collection(db: Db, collection_id: UUID) -> None:
    collections.delete_collection(db, collection_id)


@router.post("/{collection_id}/recordings")
def add_recordings(db: Db, collection_id: UUID, body: IdList) -> Count:
    return collections.add_recordings(db, collection_id, body.ids)


@router.delete("/{collection_id}/recordings")
def remove_recordings(db: Db, collection_id: UUID, body: IdList) -> Count:
    return collections.remove_recordings(db, collection_id, body.ids)


@router.post("/{collection_id}/cluster", status_code=status.HTTP_202_ACCEPTED)
def cluster(db: Db, collection_id: UUID, body: ClusterRequest) -> Job:
    return collections.cluster(db, collection_id, body, via=RequestedVia.ui)


@router.post("/{collection_id}/align", status_code=status.HTTP_202_ACCEPTED)
def align(db: Db, collection_id: UUID, body: AlignRequest) -> Job:
    return collections.align(db, collection_id, body, via=RequestedVia.ui)
