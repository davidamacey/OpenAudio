"""
Speakers API Endpoints

Speaker management and embedding operations.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.constants import TaskStatus
from app.db.session import get_db
from app.schemas.speaker import (
    SpeakerMatchResponse,
    SpeakerResponse,
    SpeakerUpdate,
    SpeakerWithSegments,
)

router = APIRouter()


@router.get("/", response_model=list[SpeakerResponse])
async def list_speakers(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum items to return"),
    file_id: UUID | None = Query(None, description="Filter by file"),
    collection_id: UUID | None = Query(None, description="Filter by collection"),
    search: str | None = Query(None, description="Search by name"),
    db: Session = Depends(get_db),
) -> list[SpeakerResponse]:
    """
    List all speakers.

    Supports filtering by file, collection, and name search.
    """
    from app.db.models.speaker import Speaker

    query = db.query(Speaker)

    if file_id:
        query = query.filter(Speaker.file_id == file_id)

    if collection_id:
        query = query.filter(Speaker.collection_id == collection_id)

    if search:
        query = query.filter(Speaker.name.ilike(f"%{search}%"))

    query = query.order_by(Speaker.created_at.desc())
    speakers = query.offset(skip).limit(limit).all()

    return [SpeakerResponse.model_validate(s) for s in speakers]


@router.get("/{speaker_id}", response_model=SpeakerWithSegments)
async def get_speaker(
    speaker_id: UUID,
    include_segments: bool = Query(True, description="Include speaker segments"),
    db: Session = Depends(get_db),
) -> SpeakerWithSegments:
    """
    Get speaker details by ID.

    Optionally includes all segments where this speaker appears.
    """
    from app.db.models.speaker import Speaker

    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    response = SpeakerWithSegments.model_validate(speaker)
    if not include_segments:
        response.segments = []

    return response


@router.put("/{speaker_id}", response_model=SpeakerResponse)
async def update_speaker(
    speaker_id: UUID,
    speaker_data: SpeakerUpdate,
    db: Session = Depends(get_db),
) -> SpeakerResponse:
    """
    Update speaker information.

    Allows renaming speakers and updating metadata.
    """
    from app.db.models.speaker import Speaker

    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    # Update fields
    if speaker_data.name is not None:
        speaker.name = speaker_data.name
    if speaker_data.metadata is not None:
        speaker.speaker_metadata = speaker_data.metadata
    if speaker_data.verified is not None:
        speaker.verified = speaker_data.verified

    db.commit()
    db.refresh(speaker)

    # Update OpenSearch if embedding exists
    if speaker.embedding:
        from app.services.opensearch_service import update_speaker_display_name

        update_speaker_display_name(str(speaker.id), speaker.name)

    return SpeakerResponse.model_validate(speaker)


@router.delete("/{speaker_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_speaker(
    speaker_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    """
    Delete a speaker.

    This will also delete all associated segments.
    """
    from app.db.models.speaker import Speaker

    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    db.delete(speaker)
    db.commit()


@router.post("/{speaker_id}/extract-embedding", status_code=status.HTTP_202_ACCEPTED)
async def extract_speaker_embedding(
    speaker_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Extract or update speaker embedding.

    Uses WeSpeaker to extract a 256-dimensional embedding from
    the speaker's segments.
    """
    from app.db.models.speaker import Speaker
    from app.db.models.task import Task
    from workers.gpu_tasks import extract_speaker_embedding as extract_task

    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    # Create task record
    task = Task(
        task_type="speaker_embedding",
        status=TaskStatus.PENDING,
        parameters={"speaker_id": str(speaker_id)},
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = extract_task.delay(str(speaker_id), str(task.id))

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "speaker_id": str(speaker_id),
        "status": TaskStatus.PENDING,
        "message": "Speaker embedding extraction task submitted",
    }


@router.post("/match", response_model=list[SpeakerMatchResponse])
async def find_matching_speakers(
    speaker_id: UUID,
    threshold: float = Query(0.7, ge=0.0, le=1.0, description="Similarity threshold"),
    limit: int = Query(10, ge=1, le=100, description="Maximum matches to return"),
    collection_id: UUID | None = Query(None, description="Limit search to collection"),
    db: Session = Depends(get_db),
) -> list[SpeakerMatchResponse]:
    """
    Find speakers matching a given speaker's voice.

    Uses vector similarity search in OpenSearch to find
    speakers with similar voice embeddings.
    """
    from app.db.models.speaker import Speaker
    from app.services.opensearch_service import find_matching_speaker, get_speaker_embedding

    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    # Get speaker embedding
    embedding = get_speaker_embedding(str(speaker_id))
    if not embedding:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Speaker has no embedding. Run extract-embedding first.",
        )

    # Find matching speakers
    # Note: This is a simplified version - real implementation would
    # use batch_find_matching_speakers for better performance
    matches = []
    match = find_matching_speaker(
        embedding=embedding,
        user_id=1,  # TODO: Get from auth
        threshold=threshold,
        collection_ids=[str(collection_id)] if collection_id else None,
        exclude_speaker_ids=[speaker.id],
    )

    if match:
        matches.append(
            SpeakerMatchResponse(
                speaker_id=match["speaker_uuid"],
                name=match["name"],
                similarity=match["confidence"],
                file_id=match.get("media_file_id"),
            )
        )

    return matches


@router.post("/merge")
async def merge_speakers(
    source_speaker_id: UUID,
    target_speaker_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Merge two speakers into one.

    All segments from the source speaker will be assigned to the target speaker.
    The source speaker will be deleted.
    """
    from app.db.models.speaker import Speaker
    from app.db.models.speaker_segment import SpeakerSegment
    from app.services.opensearch_service import merge_speaker_embeddings

    source = db.query(Speaker).filter(Speaker.id == source_speaker_id).first()
    target = db.query(Speaker).filter(Speaker.id == target_speaker_id).first()

    if not source:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source speaker {source_speaker_id} not found",
        )
    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Target speaker {target_speaker_id} not found",
        )

    # Move all segments from source to target
    db.query(SpeakerSegment).filter(SpeakerSegment.speaker_id == source_speaker_id).update(
        {SpeakerSegment.speaker_id: target_speaker_id}
    )

    # Merge embeddings in OpenSearch
    merge_speaker_embeddings(
        str(source_speaker_id),
        str(target_speaker_id),
        [],  # Collection IDs would be updated here
    )

    # Delete source speaker
    db.delete(source)
    db.commit()

    return {
        "message": "Speakers merged successfully",
        "target_speaker_id": str(target_speaker_id),
        "merged_from": str(source_speaker_id),
    }


@router.get("/{speaker_id}/appearances")
async def get_speaker_appearances(
    speaker_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get all files where a speaker appears.

    Returns a list of files with the speaker's segments in each.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.speaker import Speaker
    from app.db.models.speaker_segment import SpeakerSegment

    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    # Get all segments for this speaker
    segments = db.query(SpeakerSegment).filter(SpeakerSegment.speaker_id == speaker_id).all()

    # Group by file
    file_segments: dict[str, dict] = {}
    for seg in segments:
        file_id = str(seg.file_id)
        if file_id not in file_segments:
            file_segments[file_id] = {
                "file_id": file_id,
                "segments": [],
                "total_duration": 0,
            }
        file_segments[file_id]["segments"].append(
            {
                "start": seg.start_time,
                "end": seg.end_time,
            }
        )
        file_segments[file_id]["total_duration"] += seg.end_time - seg.start_time

    # Get file names
    file_ids = list(file_segments.keys())
    files = db.query(AudioFile).filter(AudioFile.id.in_(file_ids)).all()
    file_names = {str(f.id): f.name for f in files}

    for file_id, data in file_segments.items():
        data["file_name"] = file_names.get(file_id, "Unknown")

    return {
        "speaker_id": str(speaker_id),
        "speaker_name": speaker.name,
        "appearances": list(file_segments.values()),
        "total_files": len(file_segments),
    }
