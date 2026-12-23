"""Recordings: list, read, rename, delete with children and files (many at once in a worker),
audio, peaks, integrity."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID, uuid4

from celery import states
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError as DatabaseBusy
from sqlalchemy.exc import SQLAlchemyError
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
from app.schemas.recordings import BulkDelete, IntegrityCheck, IntegrityReport, RecordingUpdate
from app.schemas.recordings import Recording as RecordingOut
from app.services import views
from app.services.served import ServedFile
from app.storage.base import Storage, recording_prefix

ORIGINAL_MEDIA_TYPE = "application/octet-stream"
# A check no worker has picked up after this long is dropped, and then reads as failed. A bulk
# delete is sent without `expires` (optional in Celery "Calling Tasks", Expiration; a worker that
# receives an expired task marks it REVOKED): the page may stop waiting for it and says it will
# still finish, so it must not be dropped later. It waits in Redis (append-only) for a worker.
TASK_EXPIRES_S = 3600
# The `kind` of a bulk delete's result, so another task's result is never shown as one.
DELETE_RESULT_KIND = "recordings_deleted"
QUEUE_ERRORS = (OperationalError, RedisError, OSError)
# A delete starts again when new work starts on the recordings while it runs; this many times.
DELETE_ATTEMPTS = 3
# What a finished bulk delete says about the families it left, by result key.
DELETE_NOTES = (
    ("busy", "{n} could not be deleted while new work kept starting on them; try again."),
    ("failed", "{n} could not be deleted; see the worker log."),
    ("files_left", "{n} were deleted but left files in the media store; see the worker log."),
)
log = logging.getLogger(__name__)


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


@dataclass(frozen=True)
class BulkDeleted:
    """How many of the named recordings were deleted; how many families were left because new
    work kept starting on them or the database was busy (deadlock, lock timeout: try again), or
    because the database refused them; and how many deleted families left files behind."""

    deleted: int
    busy: int
    failed: int
    files_left: int


def delete_recordings(db: Session, store: Storage, recording_ids: list[UUID]) -> BulkDeleted:
    """`delete_recording` for a list, one family per transaction, each family's files removed
    after its own commit: run by the worker task (`workers.deletes`), not in a request. Unknown ids
    are passed over, and a version named beside its original goes with the original. A family
    that cannot be deleted is rolled back (SQLAlchemy 2.0, "Rolling Back": the session is usable
    again after `rollback()`), counted and logged, and the next one is tried."""
    named = list(dict.fromkeys(recording_ids))
    gone: set[UUID] = set()
    busy = failed = files_left = 0
    for public_id in named:
        if public_id in gone:
            continue
        try:
            family, left = _delete_families(db, store, [public_id])
        except (Conflict, DatabaseBusy) as exc:
            db.rollback()
            log.warning("recording %s was left: %s", public_id, exc)
            busy += 1
            continue
        except SQLAlchemyError:
            db.rollback()
            log.exception("recording %s could not be deleted", public_id)
            failed += 1
            continue
        gone |= {r.public_id for r in family}
        files_left += bool(left)
    return BulkDeleted(
        deleted=len(gone & set(named)), busy=busy, failed=failed, files_left=files_left
    )


def start_bulk_delete(recording_ids: list[UUID]) -> BulkDelete:
    """Queue `delete_recordings` for a worker; the page polls `bulk_delete_status`."""
    from app.core.celery import DELETE_TASK

    delete_id = uuid4()
    _queue(
        DELETE_TASK,
        {"recording_ids": [str(i) for i in recording_ids]},
        delete_id,
        "the delete could not be queued; retry shortly",
        expires=None,
    )
    return BulkDelete(delete_id=delete_id, status="pending")


def bulk_delete_status(delete_id: UUID) -> BulkDelete:
    """Where a queued bulk delete stands. An id the result store does not know reads as pending."""
    state, value = _task_result(delete_id, "the delete's result cannot be read; retry shortly")
    run = BulkDelete(delete_id=delete_id, status="pending")
    if state == states.SUCCESS:
        # The result store is shared: show only the result of a bulk delete.
        if not isinstance(value, dict) or value.get("kind") != DELETE_RESULT_KIND:
            raise NotFound("delete not found")
        run.status, run.count = "done", int(value["deleted"])
        run.error = (
            " ".join(note.format(n=value[key]) for key, note in DELETE_NOTES if value.get(key))
            or None
        )
    elif state == states.REVOKED:
        # A delete never expires, so only someone revoking it by hand ends it here.
        run.status, run.error = "failed", "the delete was revoked; reload to see what is left"
    elif state == states.FAILURE:
        run.status, run.error = "failed", "the delete failed; see the worker log"
    return run


def _delete_families(
    db: Session, store: Storage, public_ids: Sequence[UUID]
) -> tuple[list[Recording], list[str]]:
    """End the families' open jobs, delete the rows in one transaction, then their files (a failed
    commit leaves every file). Jobs are locked before recordings, the order a worker takes them in
    (a job, then its recording). A job created for one of them meanwhile is seen once the
    recordings are locked, and the attempt starts again. Answers the family and the storage keys
    whose files could not be removed (`_remove_files`)."""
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
    return family, _remove_files(store, [*prefixes, *outputs])


def _remove_files(store: Storage, keys: Sequence[str]) -> list[str]:
    """Remove the files of rows already deleted; answers the keys left. A failure is logged with
    the keys to remove by hand and never raised: the rows are gone, and nothing sweeps orphaned
    files, so the log is the record of them."""
    left: list[str] = []
    for key in keys:
        try:
            store.delete_prefix(key)
        except OSError as exc:
            log.warning("could not remove %s of a deleted recording: %s", key, exc.strerror or exc)
            left.append(key)
    if left:
        log.warning("files of deleted recordings left in the media store: %s", ", ".join(left))
    return left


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
    from app.core.celery import VERIFY_TASK

    public_id = get_row(db, recording_id).public_id
    db.commit()  # no transaction while the broker is called
    check_id = uuid4()
    _queue(
        VERIFY_TASK,
        {"recording_id": str(public_id)},
        check_id,
        "the check could not be queued; retry shortly",
    )
    return IntegrityCheck(check_id=check_id, recording_id=public_id, status="pending")


def verify_status(db: Session, recording_id: UUID, check_id: UUID) -> IntegrityCheck:
    """Where a queued check stands. An id the result store does not know reads as pending."""
    public_id = get_row(db, recording_id).public_id
    db.commit()  # no transaction while the result store is called
    state, value = _task_result(check_id, "the check's result cannot be read; retry shortly")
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


def _queue(
    task: str,
    kwargs: dict[str, Any],
    task_id: UUID,
    unavailable: str,
    *,
    expires: int | None = TASK_EXPIRES_S,
) -> None:
    """Send a task whose result the API polls; dropped if no worker takes it within `expires`
    seconds (None: kept until one does)."""
    from app.core.celery import celery_app

    try:
        celery_app.send_task(
            task,
            kwargs=kwargs,
            task_id=str(task_id),
            queue="cpu",
            expires=expires,
            ignore_result=False,
        )
    except QUEUE_ERRORS as exc:
        raise Unavailable(unavailable) from exc


def _task_result(task_id: UUID, unavailable: str) -> tuple[str, Any]:
    """A polled task's state, and its value once it succeeded."""
    from app.core.celery import celery_app

    try:
        result = celery_app.AsyncResult(str(task_id))
        state = result.state
        return state, (result.result if state == states.SUCCESS else None)
    except QUEUE_ERRORS as exc:
        raise Unavailable(unavailable) from exc
