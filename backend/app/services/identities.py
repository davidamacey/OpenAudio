"""Identities: people across recordings, with a voice centroid used for matching (A8)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import Conflict, Invalid, NotFound
from app.db.models import Identity as IdentityRow
from app.repositories import speakers as repo
from app.repositories.paging import decode_cursor, encode_cursor, split_page
from app.schemas.common import Page, Ref
from app.schemas.speakers import Appearance, Identity, IdentityCreate, IdentityMerge, IdentityUpdate
from app.services import speakers as speakers_service


def _wire(db: Session, rows: list[IdentityRow]) -> list[Identity]:
    counts = repo.appearance_counts(db, [r.id for r in rows])
    return [
        Identity(
            id=r.public_id,
            name=r.name,
            notes=r.notes,
            verified=r.verified,
            appearance_count=counts.get(r.id, 0),
            created_at=r.created_at,
        )
        for r in rows
    ]


def _row(db: Session, identity_id: UUID) -> IdentityRow:
    ident = repo.identity_by_public_id(db, identity_id, for_update=True)
    if ident is None:
        raise NotFound("identity not found")
    return ident


def list_identities(
    db: Session, *, q: str | None, cursor: str | None, limit: int
) -> Page[Identity]:
    after = decode_cursor(cursor)
    rows, more = split_page(
        repo.identities_page(
            db,
            q=q.strip() if q else None,
            after=after,
            limit=limit,
        ),
        limit,
    )
    nxt = encode_cursor(rows[-1].public_id) if more else None
    return Page(items=_wire(db, rows), next_cursor=nxt)


def create_identity(db: Session, body: IdentityCreate) -> Identity:
    name = body.name.strip()
    if repo.identity_name_taken(db, name):
        raise Conflict(f"an identity named {name!r} exists")
    speakers_service.lock_speakers(db, repo.recordings_of(db, body.speaker_ids))
    ident = IdentityRow(name=name, notes=body.notes, verified=False)
    db.add(ident)
    db.flush()
    if body.speaker_ids:
        speakers = repo.by_public_ids(db, list(dict.fromkeys(body.speaker_ids)))
        if len(speakers) != len(set(body.speaker_ids)):
            raise NotFound("some speakers were not found")
        old = [s.identity_id for s in speakers]
        for s in speakers:
            s.identity_id = ident.id
        speakers_service.refresh_centroids(db, [*old, ident.id])
    db.commit()
    return _wire(db, [ident])[0]


def get_identity(db: Session, identity_id: UUID) -> Identity:
    ident = repo.identity_by_public_id(db, identity_id)
    if ident is None:
        raise NotFound("identity not found")
    return _wire(db, [ident])[0]


def update_identity(db: Session, identity_id: UUID, body: IdentityUpdate) -> Identity:
    ident = _row(db, identity_id)
    if body.name is not None:
        name = body.name.strip()
        if repo.identity_name_taken(db, name, exclude_id=ident.id):
            raise Conflict(f"an identity named {name!r} exists")
        ident.name = name
    if "notes" in body.model_fields_set:
        ident.notes = body.notes
    if body.verified is not None:
        ident.verified = body.verified
    db.commit()
    return _wire(db, [ident])[0]


def delete_identity(db: Session, identity_id: UUID) -> None:
    db.delete(_row(db, identity_id))
    db.commit()


def delete_identities(db: Session, identity_ids: list[UUID]) -> int:
    """`delete_identity` for a list, in one transaction. Unknown ids are passed over; returns how
    many were deleted."""
    rows = repo.identities_by_public_ids(db, identity_ids)
    for row in rows:
        db.delete(row)
    db.commit()
    return len(rows)


def merge_identities(db: Session, identity_id: UUID, body: IdentityMerge) -> Identity:
    if identity_id in body.source_ids:
        raise Invalid("an identity cannot be merged into itself")
    rows = {
        r.public_id: r for r in repo.identities_by_public_ids(db, [identity_id, *body.source_ids])
    }
    target = rows.pop(identity_id, None)
    if target is None:
        raise NotFound("identity not found")
    if len(rows) != len(set(body.source_ids)):
        raise NotFound("some identities were not found")
    sources = list(rows.values())
    repo.relink_identity(db, [s.id for s in sources], target.id)
    for s in sources:
        db.delete(s)
    speakers_service.refresh_centroids(db, [target.id])
    db.commit()
    return _wire(db, [target])[0]


def appearances(
    db: Session, identity_id: UUID, *, cursor: str | None, limit: int
) -> Page[Appearance]:
    ident = repo.identity_by_public_id(db, identity_id)
    if ident is None:
        raise NotFound("identity not found")
    after = decode_cursor(cursor)
    rows, more = split_page(
        repo.speakers_of_identity(db, ident.id, after=after, limit=limit),
        limit,
    )
    recs = repo.recording_refs(db, [s.recording_id for s in rows])
    items = [
        Appearance(
            speaker=w, recording=Ref(id=recs[s.recording_id][0], name=recs[s.recording_id][1])
        )
        for s, w in zip(rows, speakers_service.to_wire(db, rows), strict=True)
    ]
    return Page(items=items, next_cursor=encode_cursor(rows[-1].public_id) if more else None)
