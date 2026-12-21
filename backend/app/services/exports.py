"""Exports: validate, queue the export job, serve its output files."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import Conflict, Invalid, NotFound
from app.db.enums import JobKind, RecordingStatus, RequestedVia
from app.jobs import flow
from app.repositories import collections as coll_repo
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as rec_repo
from app.repositories import speakers as speakers_repo
from app.schemas.exports import ExportRequest
from app.schemas.jobs import Job
from app.services import views
from app.services.served import ServedFile
from app.storage.base import Storage


def create_export(db: Session, body: ExportRequest, *, via: RequestedVia) -> Job:
    if body.kind != "collection" and not body.recording_ids:
        raise Invalid("give recording_ids")
    collection_id = None
    recording_id = None
    if body.collection_id is not None:
        coll = coll_repo.by_public_id(db, body.collection_id)
        if coll is None:
            raise NotFound("collection not found")
        collection_id = coll.id
    if body.recording_ids:
        found = rec_repo.ids_for_public(db, body.recording_ids)
        missing = [str(r) for r in body.recording_ids if r not in found]
        if missing:
            raise NotFound(f"recordings not found: {', '.join(missing[:5])}")
        rows = rec_repo.by_ids(db, list(found.values()))
        not_ready = [r.name for r in rows if r.status != RecordingStatus.ready]
        if not_ready:
            raise Conflict(f"not ready yet: {', '.join(not_ready[:5])}", code="not_ready")
        if len(found) == 1:
            recording_id = next(iter(found.values()))
    if body.speaker_id is not None:
        spk = speakers_repo.by_public_id(db, body.speaker_id)
        if spk is None:
            raise NotFound("speaker not found")
        if recording_id is not None and spk.recording_id != recording_id:
            raise Conflict("the speaker is not on that recording")
    job = flow.create(
        db, JobKind.export, body, via=via, recording_id=recording_id, collection_id=collection_id
    )
    flow.enqueue(db, job)
    db.commit()
    return views.job(db, job)


def output_file(db: Session, store: Storage, output_id: UUID) -> ServedFile:
    out = jobs_repo.output_by_public_id(db, output_id)
    if out is None or out.storage_key is None or not store.exists(out.storage_key):
        raise NotFound("output not found")
    return ServedFile(store.local_path(out.storage_key), out.media_type, out.name)
