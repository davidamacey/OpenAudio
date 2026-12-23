"""Upload and URL import: stream to scratch with a size bound and sha256, dedupe, queue ingest.

The original is stored once under its recording's public id and never modified again; its sha256
is kept for `/verify`. A duplicate upload links the existing recording to the requested collection
instead of being dropped (BE M13); `admit_upload` is the one rule for duplicates.
"""

from __future__ import annotations

import hashlib
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Conflict, Invalid, NotFound, TooLarge
from app.db.enums import JobKind, JobStatus, Origin, RecordingStatus, RequestedVia
from app.db.models import Collection, Job, Recording
from app.jobs import flow
from app.jobs.params import IngestParams, UrlImportParams
from app.repositories import collections as coll_repo
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as rec_repo
from app.schemas.recordings import IngestAccepted, UrlImport
from app.services import analysis_defaults, views
from app.sound.fetch import FetchError, check_url
from app.storage import base as keys
from app.storage.base import Storage

COPY_CHUNK = 1 << 20


def stage_upload(fileobj: BinaryIO, scratch: Path, max_bytes: int) -> tuple[Path, str, int]:
    """Copy an upload to a scratch file, hashing as it goes. Returns (path, sha256, size)."""
    scratch.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=scratch, prefix="upload-", delete=False) as out:
        path = Path(out.name)
        try:
            while chunk := fileobj.read(COPY_CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    raise TooLarge(f"upload is larger than {max_bytes // (1024 * 1024)} MB")
                digest.update(chunk)
                out.write(chunk)
        except BaseException:
            path.unlink(missing_ok=True)
            raise
    return path, digest.hexdigest(), size


def _collection(db: Session, collection_id: UUID | None) -> Collection | None:
    if collection_id is None:
        return None
    coll = coll_repo.by_public_id(db, collection_id)
    if coll is None:
        raise NotFound("collection not found")
    return coll


def _auto_analyze(db: Session, analyze: bool | None) -> bool:
    return analysis_defaults.load(db).auto_analyze if analyze is None else analyze


UNIQUE_ORIGINAL = "uq_recordings_source_sha256_original"
STILL_INGESTING = "the same file is still being ingested; send it again when it is ready"


@dataclass(frozen=True)
class Admitted:
    """What an upload became: its recording, that recording's ingest job, and whether the job is
    new (a new file, or a failed recording ingested again) and so still has to be sent."""

    recording: Recording
    job: Job
    new: bool

    def require_ready(self) -> Recording:
        return _require_ready(self.recording, self.new)


def _require_ready(rec: Recording, new: bool) -> Recording:
    """A copy of a file still being ingested cannot be worked on yet (a /v1 pipeline's steps, or a
    URL import that would report it as already in the library)."""
    if not new and rec.status != RecordingStatus.ready:
        raise Conflict(STILL_INGESTING, code="not_ready")
    return rec


def _claim_original(
    db: Session, sha256: str, size: int, filename: str, origin: Origin
) -> tuple[Recording, bool]:
    """The one dedupe decision for a file's bytes, made on the locked row: (recording, True) when
    the caller must ingest it (a new original, or a failed one now `ingesting` again), else the
    recording that is ingesting or ready, and False. Two callers with the same bytes at once: the
    second waits on the row lock, or its insert hits UNIQUE_ORIGINAL inside a savepoint and it reads
    the first one's row; either way it sees the first one's decision."""
    rec = rec_repo.original_by_sha(db, sha256, for_update=True)
    if rec is None:
        rec = _insert_original(db, sha256, size, filename, origin)
        if rec is not None:
            return rec, True
        rec = rec_repo.original_by_sha(db, sha256, for_update=True)
        if rec is None:
            raise Conflict("the same file was being added and then removed; send it again")
    return rec, ingest_again(rec)


def ingest_again(rec: Recording) -> bool:
    """The one rule for ingesting a known recording again (a re-upload, a URL import of the same
    bytes, a retried ingest), applied to the locked row: only a failed one is, and it is
    `ingesting` from now on, so any other caller meanwhile finds it ingesting and starts nothing."""
    if rec.status != RecordingStatus.failed:
        return False
    rec.status, rec.error = RecordingStatus.ingesting, None
    return True


def _store_original(store: Storage, rec: Recording, staged: Path, filename: str) -> None:
    """Keep the original under the recording (a failed one whose file is gone gets it again)."""
    if rec.original_key is None:
        rec.original_key = keys.original_key(rec.public_id, keys.safe_extension(filename))
    if not store.exists(rec.original_key):
        store.put(rec.original_key, staged)


def admit_upload(
    db: Session,
    store: Storage,
    staged: Path,
    sha256: str,
    size: int,
    filename: str,
    *,
    collection: Collection | None,
    analyze: bool,
    via: RequestedVia,
    parent: Job | None = None,
) -> Admitted:
    """The one dedupe rule for an uploaded file (the web upload and the /v1 tool both use it):

    - a file not in the library becomes a new recording with an ingest job;
    - a copy of a recording whose ingest failed ingests that recording again, with a new job;
    - a copy of one that is ingesting or ready returns it with its ingest job; nothing new.

    The decision is `_claim_original`'s. A new job goes under `parent` when given (it starts with
    its parent), else it is sent at commit. The staged file is moved into the store or deleted,
    whatever happens. The caller commits."""
    try:
        rec, new = _claim_original(db, sha256, size, filename, Origin.upload)
        _link(db, collection, rec)
        if new:
            _store_original(store, rec, staged, filename)
            return Admitted(rec, _new_ingest(db, rec, analyze, via, parent), True)
        job = jobs_repo.ingest_job_of(db, rec.id)
        if job is None:
            job = flow.create(db, JobKind.ingest, IngestParams(), via=via, recording_id=rec.id)
            flow.finish(db, job, JobStatus.succeeded, summary="Already in the library.")
        return Admitted(rec, job, False)
    finally:
        staged.unlink(missing_ok=True)


def admit_download(
    db: Session,
    store: Storage,
    staged: Path,
    sha256: str,
    size: int,
    filename: str,
    *,
    collection: Collection | None,
    job_id: int | None = None,
) -> tuple[Recording, bool]:
    """The upload rule for a URL import's download, which the import job ingests itself: a new
    file or a failed copy is returned `ingesting` with True (ingest it now); a ready copy is
    returned with False (a duplicate). A copy still being ingested is refused (not_ready), as for
    a /v1 upload, unless the import job `job_id` is ingesting it itself: an earlier delivery of
    the job made the recording and a worker stopped on it (acks_late redelivers the task). That
    one is resumed, True. The caller holds the job's lineage and commits."""
    rec, new = _claim_original(db, sha256, size, filename, Origin.url)
    if not new and rec.status == RecordingStatus.ingesting and job_id is not None:
        ingesting = jobs_repo.ingest_job_of(db, rec.id)
        new = ingesting is not None and ingesting.id == job_id
    _require_ready(rec, new)
    _link(db, collection, rec)
    if new:
        _store_original(store, rec, staged, filename)
    return rec, new


def _link(db: Session, collection: Collection | None, rec: Recording) -> None:
    if collection is not None:
        rec_repo.link_collection(db, collection.id, [rec.id])


def _insert_original(
    db: Session, sha256: str, size: int, filename: str, origin: Origin
) -> Recording | None:
    """A new original's row, or None when the same file was inserted first by someone else."""
    rec = Recording(
        name=Path(filename).stem[:500] or "recording",
        original_filename=Path(filename).name[:500],
        origin=origin,
        source_sha256=sha256,
        size_bytes=size,
        status=RecordingStatus.ingesting,
    )
    try:
        # SQLAlchemy 2.0 "Using SAVEPOINT": a failed insert rolls back only the savepoint.
        with db.begin_nested():
            db.add(rec)
            db.flush()
    except IntegrityError as exc:
        if getattr(getattr(exc.orig, "diag", None), "constraint_name", None) != UNIQUE_ORIGINAL:
            raise
        return None
    return rec


def _new_ingest(
    db: Session, rec: Recording, analyze: bool, via: RequestedVia, parent: Job | None
) -> Job:
    job = flow.create(
        db,
        JobKind.ingest,
        IngestParams(analyze=analyze),
        via=via,
        recording_id=rec.id,
        parent=parent,
    )
    if parent is None:
        flow.enqueue(db, job)
    return job


def accept_upload(
    db: Session,
    store: Storage,
    settings: Settings,
    fileobj: BinaryIO,
    filename: str,
    *,
    collection_id: UUID | None,
    analyze: bool | None,
    via: RequestedVia,
) -> IngestAccepted:
    collection = _collection(db, collection_id)
    auto = _auto_analyze(db, analyze)
    staged, sha, size = stage_upload(fileobj, settings.scratch_dir, settings.max_upload_bytes)
    admitted = admit_upload(
        db, store, staged, sha, size, filename, collection=collection, analyze=auto, via=via
    )
    db.commit()
    return IngestAccepted(
        recording=views.recording(db, admitted.recording), job=views.job(db, admitted.job)
    )


def accept_url(
    db: Session, settings: Settings, body: UrlImport, *, via: RequestedVia
) -> IngestAccepted:
    _collection(db, body.collection_id)
    try:
        check_url(str(body.url))
    except FetchError as exc:
        raise Invalid(str(exc), code="url_refused") from exc
    params = UrlImportParams(
        url=str(body.url), collection_id=body.collection_id, analyze=_auto_analyze(db, body.analyze)
    )
    job = flow.create(db, JobKind.url_import, params, via=via)
    flow.enqueue(db, job)
    db.commit()
    return IngestAccepted(recording=None, job=views.job(db, job))
