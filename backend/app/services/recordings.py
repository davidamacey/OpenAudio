"""Recordings: list, read, rename, delete with children and files, audio, peaks, integrity."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.db.enums import Derivation, RecordingStatus
from app.db.models import Recording
from app.repositories import collections as coll_repo
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as repo
from app.repositories.paging import decode_cursor, encode_cursor, split_page
from app.schemas.common import Page
from app.schemas.recordings import IntegrityReport, RecordingUpdate
from app.schemas.recordings import Recording as RecordingOut
from app.services import views
from app.services.served import ServedFile
from app.storage.base import Storage, recording_prefix

ORIGINAL_MEDIA_TYPE = "application/octet-stream"


def get_row(db: Session, recording_id: UUID, *, for_update: bool = False) -> Recording:
    rec = repo.by_public_id(db, recording_id, for_update=for_update)
    if rec is None:
        raise NotFound("recording not found")
    return rec


def require_ready(rec: Recording) -> Recording:
    if rec.status != RecordingStatus.ready or rec.canonical_key is None:
        raise Conflict(
            f"the recording is {rec.status.value}; wait until it is ready", code="not_ready"
        )
    return rec


def list_recordings(
    db: Session,
    *,
    collection: UUID | None,
    status: RecordingStatus | None,
    derivation: Derivation | None,
    q: str | None,
    cursor: str | None,
    limit: int,
) -> Page[RecordingOut]:
    collection_id = None
    if collection is not None:
        coll = coll_repo.by_public_id(db, collection)
        if coll is None:
            raise NotFound("collection not found")
        collection_id = coll.id
    after = decode_cursor(cursor, (datetime, int))
    rows, more = split_page(
        repo.list_page(
            db,
            collection_id=collection_id,
            status=status,
            derivation=derivation,
            q=q.strip() if q else None,
            after=(after[0], after[1]) if after else None,
            limit=limit,
        ),
        limit,
    )
    nxt = encode_cursor(rows[-1].created_at, rows[-1].id) if more else None
    return Page(items=views.recordings(db, rows), next_cursor=nxt)


def get_recording(db: Session, recording_id: UUID) -> RecordingOut:
    return views.recording(db, get_row(db, recording_id))


def update_recording(db: Session, recording_id: UUID, body: RecordingUpdate) -> RecordingOut:
    rec = get_row(db, recording_id, for_update=True)
    rec.name = body.name.strip()
    db.commit()
    return views.recording(db, rec)


def delete_recording(db: Session, store: Storage, recording_id: UUID) -> None:
    """Delete the recording, every derived version (database cascade) and all their files (M8)."""
    rec = get_row(db, recording_id, for_update=True)
    family = repo.tree(db, rec.id)
    prefixes = [recording_prefix(r.public_id) for r in family]
    outputs = [
        o.storage_key
        for group in jobs_repo.outputs_of(
            db, jobs_repo.ids_for_recordings(db, [r.id for r in family])
        ).values()
        for o in group
        if o.storage_key and o.storage_key.startswith("outputs/")
    ]
    db.delete(rec)
    db.commit()
    for prefix in prefixes:
        store.delete_prefix(prefix)
    for key in outputs:
        store.delete_prefix(key)


def delete_recordings(db: Session, store: Storage, recording_ids: list[UUID]) -> int:
    """`delete_recording` for a list, in one transaction. Unknown ids are passed over; returns how
    many of the named recordings were deleted."""
    family = repo.families(db, recording_ids)
    ids = [r.id for r in family]
    prefixes = [recording_prefix(r.public_id) for r in family]
    outputs = [
        o.storage_key
        for group in jobs_repo.outputs_of(db, jobs_repo.ids_for_recordings(db, ids)).values()
        for o in group
        if o.storage_key and o.storage_key.startswith("outputs/")
    ]
    deleted = len({r.public_id for r in family} & set(recording_ids))
    repo.delete_by_ids(db, ids)
    db.commit()
    for prefix in (*prefixes, *outputs):
        store.delete_prefix(prefix)
    return deleted


def audio_file(
    db: Session, store: Storage, recording_id: UUID, variant: Literal["canonical", "original"]
) -> ServedFile:
    rec = get_row(db, recording_id)
    if variant == "original":
        key = rec.original_key or rec.canonical_key
        if key is None:
            raise NotFound("the recording has no stored file yet")
        name = rec.original_filename or f"{rec.public_id}.{key.rsplit('.', 1)[-1]}"
        media_type = ORIGINAL_MEDIA_TYPE if rec.original_key else "audio/flac"
        return ServedFile(store.local_path(key), media_type, name)
    require_ready(rec)
    assert rec.canonical_key is not None
    return ServedFile(store.local_path(rec.canonical_key), "audio/flac", None)


def peaks_file(db: Session, store: Storage, recording_id: UUID) -> ServedFile:
    rec = get_row(db, recording_id)
    if rec.peaks_key is None or not store.exists(rec.peaks_key):
        raise NotFound("peaks are not ready", code="not_ready")
    return ServedFile(store.local_path(rec.peaks_key), "application/json")


def versions(db: Session, recording_id: UUID) -> list[RecordingOut]:
    rec = get_row(db, recording_id)
    return views.recordings(db, repo.tree(db, repo.root_of(db, rec).id))


def verify_original(db: Session, store: Storage, recording_id: UUID) -> IntegrityReport:
    """Hash the stored original again; it must equal the sha256 taken while it was uploaded."""
    rec = get_row(db, recording_id)
    key = rec.original_key or rec.canonical_key
    if key is None or not store.exists(key):
        return IntegrityReport(
            recording_id=rec.public_id,
            stored_sha256=rec.source_sha256,
            ok=False,
            detail="the stored file is missing",
        )
    digest = hashlib.sha256()
    with store.open(key) as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    computed = digest.hexdigest()
    ok = computed == rec.source_sha256
    return IntegrityReport(
        recording_id=rec.public_id,
        stored_sha256=rec.source_sha256,
        computed_sha256=computed,
        ok=ok,
        detail="the original is unchanged" if ok else "the original no longer matches its sha256",
    )
