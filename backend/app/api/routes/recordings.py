"""Recordings: upload, URL import, list, get, rename, delete, audio, peaks, versions."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import Config, Db, Store
from app.db.enums import Derivation, RecordingStatus, RequestedVia
from app.schemas.common import Count, DeleteIds, Limit, Page
from app.schemas.event_scores import EventPreview, EventScores, KeepThreshold, Threshold
from app.schemas.recordings import (
    BulkDelete,
    IngestAccepted,
    IntegrityCheck,
    Peaks,
    Recording,
    RecordingUpdate,
    UrlImport,
)
from app.services import event_scores, ingest, recordings

router = APIRouter(prefix="/recordings", tags=["recordings"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
)
def upload_recording(
    db: Db,
    store: Store,
    settings: Config,
    file: Annotated[UploadFile, File(description="Any audio or video file")],
    collection_id: Annotated[UUID | None, Form()] = None,
    analyze: Annotated[bool | None, Form()] = None,
) -> IngestAccepted:
    return ingest.accept_upload(
        db,
        store,
        settings,
        file.file,
        file.filename or "upload",
        collection_id=collection_id,
        analyze=analyze,
        via=RequestedVia.upload,
    )


@router.post("/import-url", status_code=status.HTTP_202_ACCEPTED)
def import_url(db: Db, settings: Config, body: UrlImport) -> IngestAccepted:
    return ingest.accept_url(db, settings, body, via=RequestedVia.ui)


@router.post("/bulk-delete", status_code=status.HTTP_202_ACCEPTED)
def delete_recordings(body: DeleteIds) -> BulkDelete:
    """Queue a delete of the recordings with their versions and files, one family at a time;
    poll the answer's `delete_id`."""
    return recordings.start_bulk_delete(body.ids)


@router.get("/bulk-delete/{delete_id}")
def get_bulk_delete(delete_id: UUID) -> BulkDelete:
    return recordings.bulk_delete_status(delete_id)


@router.get("")
def list_recordings(
    db: Db,
    collection: UUID | None = None,
    status: RecordingStatus | None = None,
    derivation: Derivation | None = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[Recording]:
    return recordings.list_recordings(
        db,
        collection=collection,
        status=status,
        derivation=derivation,
        q=q,
        cursor=cursor,
        limit=limit,
    )


@router.get("/{recording_id}")
def get_recording(db: Db, recording_id: UUID) -> Recording:
    return recordings.get_recording(db, recording_id)


@router.patch("/{recording_id}")
def update_recording(db: Db, recording_id: UUID, body: RecordingUpdate) -> Recording:
    return recordings.update_recording(db, recording_id, body)


@router.delete("/{recording_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recording(db: Db, store: Store, recording_id: UUID) -> None:
    recordings.delete_recording(db, store, recording_id)


@router.get(
    "/{recording_id}/audio",
    response_class=FileResponse,
    responses={200: {"content": {"audio/flac": {}, "application/octet-stream": {}}}},
)
def get_audio(
    db: Db,
    store: Store,
    recording_id: UUID,
    variant: Literal["canonical", "original"] = "canonical",
) -> FileResponse:
    served = recordings.audio_file(db, store, recording_id, variant)
    return FileResponse(served.path, media_type=served.media_type, filename=served.filename)


@router.get(
    "/{recording_id}/peaks",
    response_class=FileResponse,
    responses={200: {"model": Peaks}},
)
def get_peaks(db: Db, store: Store, recording_id: UUID) -> FileResponse:
    served = recordings.peaks_file(db, store, recording_id)
    return FileResponse(served.path, media_type=served.media_type)


@router.get("/{recording_id}/versions")
def get_versions(db: Db, recording_id: UUID) -> list[Recording]:
    return recordings.versions(db, recording_id)


@router.post("/{recording_id}/verify", status_code=status.HTTP_202_ACCEPTED)
def verify_original(db: Db, recording_id: UUID) -> IntegrityCheck:
    """Queue a hash of the untouched original, compared with the sha256 stored at ingest."""
    return recordings.start_verify(db, recording_id)


@router.get("/{recording_id}/verify/{check_id}")
def get_verify(db: Db, recording_id: UUID, check_id: UUID) -> IntegrityCheck:
    return recordings.verify_status(db, recording_id, check_id)


@router.get("/{recording_id}/event-scores")
def get_event_scores(db: Db, store: Store, recording_id: UUID) -> EventScores:
    """Whether the sound events can be found again at another threshold, and from which one on."""
    return event_scores.available(db, store, recording_id)


@router.get("/{recording_id}/event-scores/events")
def preview_events(
    db: Db, store: Store, recording_id: UUID, threshold: Annotated[Threshold, Query()]
) -> EventPreview:
    """The sound events at this threshold, from the stored scores: no model runs, nothing changes."""
    return event_scores.preview(db, store, recording_id, threshold)


@router.post("/{recording_id}/event-scores/keep")
def keep_events(db: Db, store: Store, recording_id: UUID, body: KeepThreshold) -> Count:
    """Make the events at this threshold the recording's own; the ones a person edited stay."""
    return event_scores.keep(db, store, recording_id, body)
