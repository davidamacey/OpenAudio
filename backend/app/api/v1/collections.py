"""
Collections API Endpoints

CRUD operations for audio file collections.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.collection import (
    CollectionCreate,
    CollectionResponse,
    CollectionUpdate,
    CollectionWithFiles,
)
from app.services.collection_service import CollectionService

router = APIRouter()


@router.post("/", response_model=CollectionResponse, status_code=status.HTTP_201_CREATED)
async def create_collection(
    collection_data: CollectionCreate,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Create a new collection.

    Collections are used to organize audio files and enable cross-file
    speaker clustering and analysis.
    """
    service = CollectionService(db)
    collection = service.create_collection(
        name=collection_data.name,
        description=collection_data.description,
        metadata=collection_data.metadata,
    )
    return CollectionResponse.model_validate(collection)


@router.get("/", response_model=list[CollectionResponse])
async def list_collections(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum items to return"),
    search: str | None = Query(None, description="Search term for name/description"),
    db: Session = Depends(get_db),
) -> list[CollectionResponse]:
    """
    List all collections.

    Supports pagination and optional search filtering.
    """
    service = CollectionService(db)
    collections = service.list_collections(skip=skip, limit=limit, search=search)
    return [CollectionResponse.model_validate(c) for c in collections]


@router.get("/{collection_id}", response_model=CollectionWithFiles)
async def get_collection(
    collection_id: UUID,
    include_files: bool = Query(True, description="Include file list in response"),
    db: Session = Depends(get_db),
) -> CollectionWithFiles:
    """
    Get a collection by ID.

    Returns full collection data including files (with presigned URLs),
    speakers, events, VAD segments, emotion segments, and alignments.
    """
    import logging
    import os

    from app.core.config import settings
    from app.db.models.emotion_segment import EmotionSegment
    from app.db.models.sound_event import SoundEvent
    from app.db.models.speaker_segment import SpeakerSegment
    from app.db.models.vad_segment import VadSegment
    from app.services.minio_service import minio_service

    logger = logging.getLogger(__name__)

    service = CollectionService(db)
    try:
        collection = service.get_collection(collection_id)
    except Exception as e:
        logger.exception(f"Error fetching collection {collection_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error loading collection: {e!s}",
        )
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    try:
        # Build file list with presigned URLs
        file_list = []
        if include_files and collection.files:
            for f in collection.files:
                try:
                    url = minio_service.get_presigned_url(
                        settings.MINIO_BUCKET_AUDIO,
                        os.path.basename(f.storage_path),
                        expires=3600,
                    )
                except Exception as e:
                    logger.warning(f"Failed to generate presigned URL for {f.id}: {e}")
                    url = ""

                file_list.append(
                    {
                        "id": f.id,
                        "name": f.name,
                        "original_filename": f.original_filename,
                        "file_format": f.file_format,
                        "file_size": f.file_size,
                        "duration": f.duration,
                        "sample_rate": f.sample_rate,
                        "channels": f.channels,
                        "url": url,
                        "created_at": f.created_at,
                        "updated_at": f.updated_at,
                    }
                )

        # Build speakers with segments (single batch query instead of N+1)
        speaker_list = []
        if collection.speakers:
            speaker_ids = [s.id for s in collection.speakers]
            all_segments = (
                db.query(SpeakerSegment)
                .filter(SpeakerSegment.speaker_id.in_(speaker_ids))
                .order_by(SpeakerSegment.start_time)
                .all()
            )
            # Group segments by speaker
            segments_by_speaker: dict = {}
            for seg in all_segments:
                segments_by_speaker.setdefault(seg.speaker_id, []).append(seg)

            for s in collection.speakers:
                segs = segments_by_speaker.get(s.id, [])
                speaker_list.append(
                    {
                        "id": s.id,
                        "name": s.name,
                        "verified": s.verified,
                        "file_id": s.file_id,
                        "total_speaking_time": s.total_speaking_time or 0.0,
                        "segment_count": s.segment_count or 0,
                        "segments": [
                            {
                                "id": seg.id,
                                "speaker_id": seg.speaker_id,
                                "file_id": seg.file_id,
                                "start_time": seg.start_time,
                                "end_time": seg.end_time,
                                "confidence": seg.confidence,
                            }
                            for seg in segs
                        ],
                    }
                )

        # Collect events from all files in the collection
        file_ids = [f.id for f in collection.files] if collection.files else []
        event_list = []
        if file_ids:
            events = (
                db.query(SoundEvent)
                .filter(SoundEvent.file_id.in_(file_ids))
                .order_by(SoundEvent.start_time)
                .all()
            )
            event_list = [
                {
                    "id": e.id,
                    "file_id": e.file_id,
                    "label": e.label,
                    "category": e.category,
                    "start_time": e.start_time,
                    "end_time": e.end_time,
                    "confidence": e.confidence,
                    "model": e.model,
                }
                for e in events
            ]

        # Collect VAD segments
        vad_list = []
        if file_ids:
            try:
                vad_segments = (
                    db.query(VadSegment)
                    .filter(VadSegment.file_id.in_(file_ids))
                    .order_by(VadSegment.start_time)
                    .all()
                )
                vad_list = [
                    {
                        "id": v.id,
                        "file_id": v.file_id,
                        "start_time": v.start_time,
                        "end_time": v.end_time,
                        "confidence": v.confidence,
                        "is_speech": v.is_speech,
                    }
                    for v in vad_segments
                ]
            except Exception as e:
                logger.warning(f"Failed to load VAD segments: {e}")

        # Collect emotion segments
        emotion_list = []
        if file_ids:
            try:
                emotion_segments = (
                    db.query(EmotionSegment)
                    .filter(EmotionSegment.file_id.in_(file_ids))
                    .order_by(EmotionSegment.start_time)
                    .all()
                )
                emotion_list = [
                    {
                        "id": e.id,
                        "file_id": e.file_id,
                        "start_time": e.start_time,
                        "end_time": e.end_time,
                        "emotion": e.emotion,
                        "confidence": e.confidence,
                        "scores": e.scores,
                    }
                    for e in emotion_segments
                ]
            except Exception as e:
                logger.warning(f"Failed to load emotion segments: {e}")

        # Load alignments from collection metadata.
        # Frontend stores camelCase keys (fileId), schema expects snake_case (file_id).
        alignments = []
        if collection.collection_metadata and "alignments" in collection.collection_metadata:
            raw_alignments = collection.collection_metadata["alignments"]
            for a in raw_alignments:
                alignments.append(
                    {
                        "file_id": a.get("file_id") or a.get("fileId", ""),
                        "offset": a.get("offset", 0),
                        "gain": a.get("gain", 1),
                        "muted": a.get("muted", False),
                        "solo": a.get("solo", False),
                    }
                )

        return CollectionWithFiles(
            id=collection.id,
            name=collection.name,
            description=collection.description,
            metadata=collection.collection_metadata,
            created_at=collection.created_at,
            updated_at=collection.updated_at,
            file_count=collection.file_count,
            total_duration=collection.total_duration,
            files=file_list,
            speakers=speaker_list,
            events=event_list,
            vad_segments=vad_list,
            emotion_segments=emotion_list,
            alignments=alignments,
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error building collection response for {collection_id}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error building collection response: {e!s}",
        )


@router.put("/{collection_id}", response_model=CollectionResponse)
async def update_collection(
    collection_id: UUID,
    collection_data: CollectionUpdate,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Update a collection.

    Only provided fields will be updated.
    """
    service = CollectionService(db)
    collection = service.update_collection(
        collection_id=collection_id,
        name=collection_data.name,
        description=collection_data.description,
        metadata=collection_data.metadata,
    )
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )
    return CollectionResponse.model_validate(collection)


@router.delete("/{collection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_collection(
    collection_id: UUID,
    delete_files: bool = Query(False, description="Also delete associated files"),
    db: Session = Depends(get_db),
) -> None:
    """
    Delete a collection.

    Optionally deletes all files in the collection.
    """
    service = CollectionService(db)
    success = service.delete_collection(collection_id, delete_files=delete_files)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )


@router.post("/{collection_id}/files/{file_id}", response_model=CollectionResponse)
async def add_file_to_collection(
    collection_id: UUID,
    file_id: UUID,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Add a file to a collection.
    """
    service = CollectionService(db)
    collection = service.add_file_to_collection(collection_id, file_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection or file not found",
        )
    return CollectionResponse.model_validate(collection)


@router.delete("/{collection_id}/files/{file_id}", response_model=CollectionResponse)
async def remove_file_from_collection(
    collection_id: UUID,
    file_id: UUID,
    db: Session = Depends(get_db),
) -> CollectionResponse:
    """
    Remove a file from a collection.
    """
    service = CollectionService(db)
    collection = service.remove_file_from_collection(collection_id, file_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Collection or file not found",
        )
    return CollectionResponse.model_validate(collection)


class AlignmentEntry(BaseModel):
    """A single track alignment entry."""

    file_id: str
    offset: float = 0
    gain: float = 1.0
    muted: bool = False
    solo: bool = False


class AlignmentUpdateRequest(BaseModel):
    """Request body for updating track alignments."""

    alignments: list[AlignmentEntry]


@router.put("/{collection_id}/alignments", response_model=CollectionWithFiles)
async def update_alignments(
    collection_id: UUID,
    request: AlignmentUpdateRequest,
    db: Session = Depends(get_db),
) -> CollectionWithFiles:
    """
    Update track alignments for a collection.

    Stores alignment data (offset, gain, mute, solo) for each track
    in the collection metadata.
    """
    service = CollectionService(db)
    collection = service.get_collection(collection_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    # Normalize alignment entries to dicts for storage
    normalized = []
    for a in request.alignments:
        normalized.append(
            {
                "file_id": a.file_id,
                "offset": a.offset,
                "gain": a.gain,
                "muted": a.muted,
                "solo": a.solo,
            }
        )

    metadata = collection.collection_metadata or {}
    metadata["alignments"] = normalized
    collection.collection_metadata = metadata

    # Force SQLAlchemy to detect the change on JSONB column
    from sqlalchemy.orm.attributes import flag_modified

    flag_modified(collection, "collection_metadata")

    db.commit()
    db.refresh(collection)

    # Build full response via the get_collection endpoint logic
    return await get_collection(collection_id, include_files=True, db=db)


@router.get("/{collection_id}/files/{file_id}/url")
async def get_collection_file_url(
    collection_id: UUID,
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get a presigned URL for an audio file within a collection.

    Generates a time-limited MinIO URL for browser-based audio playback.
    """
    import os

    from app.core.config import settings
    from app.db.models.audio_file import AudioFile
    from app.services.minio_service import minio_service

    service = CollectionService(db)
    collection = service.get_collection(collection_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    audio_file = (
        db.query(AudioFile)
        .filter(AudioFile.id == file_id, AudioFile.collection_id == collection_id)
        .first()
    )
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found in collection {collection_id}",
        )

    try:
        url = minio_service.get_presigned_url(
            settings.MINIO_BUCKET_AUDIO,
            os.path.basename(audio_file.storage_path),
            expires=3600,
        )
        return {"url": url, "expires_in": 3600}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate stream URL: {e!s}",
        )


@router.post("/{collection_id}/cluster-speakers", status_code=status.HTTP_202_ACCEPTED)
async def cluster_collection_speakers(
    collection_id: UUID,
    threshold: float = Query(0.7, ge=0.0, le=1.0, description="Clustering threshold"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Trigger cross-file speaker clustering for a collection.

    This creates a background task to analyze all speaker embeddings
    in the collection and cluster them by similarity.
    """
    from workers.cpu_tasks import cluster_speakers

    service = CollectionService(db)
    collection = service.get_collection(collection_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    # Submit clustering task
    task = cluster_speakers.delay(str(collection_id), threshold)

    return {
        "task_id": task.id,
        "collection_id": str(collection_id),
        "status": "submitted",
        "message": "Speaker clustering task submitted",
    }
