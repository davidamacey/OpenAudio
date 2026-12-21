"""Upload and URL import: stream to scratch with a size bound and sha256, dedupe, queue ingest.

The original is stored once under its recording's public id and never modified again; its sha256
is kept for `/verify`. A duplicate upload links the existing recording to the requested collection
instead of being dropped (BE M13).
"""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Invalid, NotFound, TooLarge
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


def create_original(
    db: Session,
    store: Storage,
    staged: Path,
    sha256: str,
    size: int,
    filename: str,
    collection: Collection | None,
) -> Recording:
    """A new recording whose untouched original is stored under its public id."""
    rec = Recording(
        name=Path(filename).stem[:500] or "recording",
        original_filename=Path(filename).name[:500],
        origin=Origin.upload,
        source_sha256=sha256,
        size_bytes=size,
        status=RecordingStatus.ingesting,
    )
    db.add(rec)
    db.flush()
    rec.original_key = keys.original_key(rec.public_id, keys.safe_extension(filename))
    store.put(rec.original_key, staged)
    if collection is not None:
        rec_repo.link_collection(db, collection.id, [rec.id])
    return rec


def register_upload(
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
) -> tuple[Recording, Job, bool]:
    """Create (or find) the recording for a staged file and its ingest job; commit; returns
    (recording, job, duplicate)."""
    existing = rec_repo.original_by_sha(db, sha256)
    if existing is not None:
        staged.unlink(missing_ok=True)
        if collection is not None:
            rec_repo.link_collection(db, collection.id, [existing.id])
        job = jobs_repo.latest_for_recording(db, existing.id)
        if job is None:
            job = flow.create(
                db, JobKind.ingest, IngestParams(analyze=False), via=via, recording_id=existing.id
            )
            flow.finish(db, job, JobStatus.succeeded, summary="Already in the library.")
        db.commit()
        return existing, job, True
    rec = create_original(db, store, staged, sha256, size, filename, collection)
    job = flow.create(
        db, JobKind.ingest, IngestParams(analyze=analyze), via=via, recording_id=rec.id
    )
    flow.enqueue(db, job)
    db.commit()
    return rec, job, False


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
    staged, sha, size = stage_upload(fileobj, settings.scratch_dir, settings.max_upload_bytes)
    rec, job, _ = register_upload(
        db,
        store,
        staged,
        sha,
        size,
        filename,
        collection=collection,
        analyze=_auto_analyze(db, analyze),
        via=via,
    )
    return IngestAccepted(recording=views.recording(db, rec), job=views.job(db, job))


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
