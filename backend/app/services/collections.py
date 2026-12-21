"""Collections: CRUD, membership, speaker clustering and alignment jobs."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.db.enums import JobKind, JobStatus, RequestedVia
from app.db.models import Collection as Row
from app.jobs import flow
from app.repositories import collections as repo
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as rec_repo
from app.repositories.paging import decode_cursor, encode_cursor, split_page
from app.schemas.collections import (
    AlignRequest,
    ClusterRequest,
    Collection,
    CollectionCreate,
    CollectionUpdate,
)
from app.schemas.common import Count, Page
from app.schemas.jobs import Job
from app.services import views


def _wire(db: Session, rows: list[Row]) -> list[Collection]:
    ids = [r.id for r in rows]
    counts = rec_repo.count_in_collections(db, ids)
    aligned = jobs_repo.latest_results(db, ids, JobKind.align, JobStatus.succeeded)
    return [
        Collection(
            id=r.public_id,
            name=r.name,
            description=r.description,
            recording_count=counts.get(r.id, 0),
            alignment=_offsets(aligned.get(r.id)),
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


def _offsets(result: dict[str, object] | None) -> dict[str, float] | None:
    offsets = (result or {}).get("offsets_s")
    if not isinstance(offsets, dict):
        return None
    return {str(k): float(v) for k, v in offsets.items()}


def get_row(db: Session, collection_id: UUID) -> Row:
    row = repo.by_public_id(db, collection_id)
    if row is None:
        raise NotFound("collection not found")
    return row


def list_collections(db: Session, *, cursor: str | None, limit: int) -> Page[Collection]:
    after = decode_cursor(cursor, (datetime, int))
    rows, more = split_page(
        repo.list_page(db, after=(after[0], after[1]) if after else None, limit=limit), limit
    )
    nxt = encode_cursor(rows[-1].created_at, rows[-1].id) if more else None
    return Page(items=_wire(db, rows), next_cursor=nxt)


def create_collection(db: Session, body: CollectionCreate) -> Collection:
    name = body.name.strip()
    if repo.name_taken(db, name):
        raise Conflict(f"a collection named {name!r} exists")
    row = Row(name=name, description=body.description)
    db.add(row)
    db.commit()
    return _wire(db, [row])[0]


def get_collection(db: Session, collection_id: UUID) -> Collection:
    return _wire(db, [get_row(db, collection_id)])[0]


def update_collection(db: Session, collection_id: UUID, body: CollectionUpdate) -> Collection:
    row = get_row(db, collection_id)
    if body.name is not None:
        name = body.name.strip()
        if repo.name_taken(db, name, exclude_id=row.id):
            raise Conflict(f"a collection named {name!r} exists")
        row.name = name
    if "description" in body.model_fields_set:
        row.description = body.description
    db.commit()
    return _wire(db, [row])[0]


def delete_collection(db: Session, collection_id: UUID) -> None:
    """The collection and its membership go; the recordings stay in the library (BE M8)."""
    db.delete(get_row(db, collection_id))
    db.commit()


def _recording_ids(db: Session, ids: list[UUID]) -> list[int]:
    found = rec_repo.ids_for_public(db, ids)
    missing = [str(i) for i in ids if i not in found]
    if missing:
        raise NotFound(f"recordings not found: {', '.join(missing[:5])}")
    return list(dict.fromkeys(found[i] for i in ids))


def add_recordings(db: Session, collection_id: UUID, ids: list[UUID]) -> Count:
    row = get_row(db, collection_id)
    count = rec_repo.link_collection(db, row.id, _recording_ids(db, ids))
    db.commit()
    return Count(count=count)


def remove_recordings(db: Session, collection_id: UUID, ids: list[UUID]) -> Count:
    row = get_row(db, collection_id)
    count = rec_repo.unlink_collection(db, row.id, _recording_ids(db, ids))
    db.commit()
    return Count(count=count)


def _collection_job(
    db: Session, row: Row, kind: JobKind, body: ClusterRequest | AlignRequest, via: RequestedVia
) -> Job:
    if rec_repo.count_in_collections(db, [row.id]).get(row.id, 0) < 2:
        raise Conflict("the collection needs at least two recordings")
    job = flow.create(db, kind, body, via=via, collection_id=row.id)
    flow.enqueue(db, job)
    db.commit()
    return views.job(db, job)


def cluster(db: Session, collection_id: UUID, body: ClusterRequest, *, via: RequestedVia) -> Job:
    return _collection_job(db, get_row(db, collection_id), JobKind.cluster, body, via)


def align(db: Session, collection_id: UUID, body: AlignRequest, *, via: RequestedVia) -> Job:
    row = get_row(db, collection_id)
    if body.reference_id is not None and body.reference_id not in rec_repo.ids_for_public(
        db, [body.reference_id]
    ):
        raise NotFound("reference recording not found")
    return _collection_job(db, row, JobKind.align, body, via)
