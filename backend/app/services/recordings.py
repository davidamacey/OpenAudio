"""Recordings: list, read, rename, delete with children and files, audio, peaks, integrity."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal
from uuid import UUID, uuid4

from celery import states
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, Unavailable
from app.core.hashing import sha256_file
from app.db.enums import Derivation, RecordingStatus
from app.db.models import Recording
from app.jobs import flow
from app.repositories import collections as coll_repo
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as repo
from app.repositories.paging import decode_cursor, encode_cursor, split_page
from app.schemas.common import Page
from app.schemas.recordings import IntegrityCheck, IntegrityReport, RecordingUpdate
from app.schemas.recordings import Recording as RecordingOut
from app.services import views
from app.services.served import ServedFile
from app.storage.base import Storage, recording_prefix

ORIGINAL_MEDIA_TYPE = "application/octet-stream"
# A check no worker has picked up after this long is dropped, and then reads as failed.
VERIFY_EXPIRES_S = 3600
QUEUE_ERRORS = (OperationalError, RedisError, OSError)
# A delete starts again when new work starts on the recordings while it runs; this many times.
DELETE_ATTEMPTS = 3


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
    after = decode_cursor(cursor)
    rows, more = split_page(
        repo.list_page(
            db,
            collection_id=collection_id,
            status=status,
            derivation=derivation,
            q=q.strip() if q else None,
            after=after,
            limit=limit,
        ),
        limit,
    )
    nxt = encode_cursor(rows[-1].public_id) if more else None
    return Page(items=views.recordings(db, rows), next_cursor=nxt)


def get_recording(db: Session, recording_id: UUID) -> RecordingOut:
    return views.recording(db, get_row(db, recording_id))


def update_recording(db: Session, recording_id: UUID, body: RecordingUpdate) -> RecordingOut:
    rec = get_row(db, recording_id, for_update=True)
    rec.name = body.name.strip()
    db.commit()
    return views.recording(db, rec)


def delete_recording(db: Session, store: Storage, recording_id: UUID) -> None:
    """Delete the recording, every derived version and all their files (M8)."""
    _delete_families(db, store, [get_row(db, recording_id).public_id])


def delete_recordings(db: Session, store: Storage, recording_ids: list[UUID]) -> int:
    """`delete_recording` for a list, in one transaction. Unknown ids are passed over; returns how
    many of the named recordings were deleted."""
    family = _delete_families(db, store, recording_ids)
    return len({r.public_id for r in family} & set(recording_ids))


def _delete_families(db: Session, store: Storage, public_ids: Sequence[UUID]) -> list[Recording]:
    """End the families' open jobs, delete the rows in one transaction, then their files (a failed
    commit leaves every file). Jobs are locked before recordings, the order a worker takes them in
    (a job, then its recording). A job created for one of them meanwhile is seen once the
    recordings are locked, and the attempt starts again."""
    for _attempt in range(DELETE_ATTEMPTS):
        loose = repo.families(db, public_ids, for_update=False)
        flow.end_before_delete(db, jobs_repo.open_ids_for_recordings(db, [r.id for r in loose]))
        family = repo.families(db, public_ids)
        if not jobs_repo.open_ids_for_recordings(db, [r.id for r in family]):
            break
        db.rollback()
    else:
        raise Conflict("new work keeps starting on these recordings; try again shortly")
    ids = [r.id for r in family]
    prefixes = [recording_prefix(r.public_id) for r in family]
    outputs = [
        o.storage_key
        for group in jobs_repo.outputs_of(db, jobs_repo.ids_for_recordings(db, ids)).values()
        for o in group
        if o.storage_key and o.storage_key.startswith("outputs/")
    ]
    repo.delete_by_ids(db, ids)
    db.commit()
    for prefix in (*prefixes, *outputs):
        store.delete_prefix(prefix)
    return family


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
    """Hash the stored original again; it must equal the sha256 taken while it was uploaded.
    Reads the whole file: run by the worker task, not in a request."""
    rec = get_row(db, recording_id)
    public_id, stored = rec.public_id, rec.source_sha256
    key = rec.original_key or rec.canonical_key
    db.commit()  # no transaction while the file is read
    if key is None or not store.exists(key):
        return IntegrityReport(
            recording_id=public_id,
            stored_sha256=stored,
            ok=False,
            detail="the stored file is missing",
        )
    computed = sha256_file(store.local_path(key))
    ok = computed == stored
    return IntegrityReport(
        recording_id=public_id,
        stored_sha256=stored,
        computed_sha256=computed,
        ok=ok,
        detail="the original is unchanged" if ok else "the original no longer matches its sha256",
    )


def start_verify(db: Session, recording_id: UUID) -> IntegrityCheck:
    """Queue verify_original for a worker."""
    from app.core.celery import VERIFY_TASK, celery_app

    public_id = get_row(db, recording_id).public_id
    db.commit()  # no transaction while the broker is called
    check_id = uuid4()
    try:
        celery_app.send_task(
            VERIFY_TASK,
            kwargs={"recording_id": str(public_id)},
            task_id=str(check_id),
            queue="cpu",
            expires=VERIFY_EXPIRES_S,
            ignore_result=False,
        )
    except QUEUE_ERRORS as exc:
        raise Unavailable("the check could not be queued; retry shortly") from exc
    return IntegrityCheck(check_id=check_id, recording_id=public_id, status="pending")


def verify_status(db: Session, recording_id: UUID, check_id: UUID) -> IntegrityCheck:
    """Where a queued check stands. An id the result store does not know reads as pending."""
    from app.core.celery import celery_app

    public_id = get_row(db, recording_id).public_id
    db.commit()  # no transaction while the result store is called
    try:
        result = celery_app.AsyncResult(str(check_id))
        state = result.state
        value = result.result if state == states.SUCCESS else None
    except QUEUE_ERRORS as exc:
        raise Unavailable("the check's result cannot be read; retry shortly") from exc
    check = IntegrityCheck(check_id=check_id, recording_id=public_id, status="pending")
    if state == states.SUCCESS:
        # The result store is shared: show only a report of this recording.
        if not isinstance(value, dict) or value.get("recording_id") != str(public_id):
            raise NotFound("check not found")
        check.status, check.report = "done", IntegrityReport.model_validate(value)
    elif state == states.REVOKED:
        check.status, check.error = "failed", "no worker picked the check up; check the workers"
    elif state == states.FAILURE:
        check.status, check.error = "failed", "the check failed; see the worker log"
    return check
