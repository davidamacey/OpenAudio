"""
Export API Endpoints

Audio export operations for regions, speakers, events, and collections.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import EXPORT_BIT_DEPTHS, EXPORT_SAMPLE_RATES, ExportFormat, TaskStatus
from app.core.utils import sanitize_filename
from app.db.session import get_db


class MultiRegionExportRequest(BaseModel):
    """Request body for multi-file region export."""

    file_ids: list[UUID]
    start_time: float
    end_time: float
    format: str = "wav"
    mode: str = "separate"
    sample_rate: int = 44100


router = APIRouter()


@router.post("/region/{file_id}", status_code=status.HTTP_202_ACCEPTED)
async def export_region(
    file_id: UUID,
    start_time: float = Query(..., ge=0, description="Start time in seconds"),
    end_time: float = Query(..., gt=0, description="End time in seconds"),
    format: str = Query("wav", description="Export format"),
    sample_rate: int = Query(44100, description="Sample rate"),
    bit_depth: int = Query(16, description="Bit depth"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Export a specific time region from an audio file.

    Creates a background task to extract and convert the audio region.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.export_tasks import export_region as export_task

    # Validate parameters
    if end_time <= start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be greater than start_time",
        )

    if format not in [ExportFormat.WAV, ExportFormat.MP3, ExportFormat.FLAC, ExportFormat.OGG]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid format. Supported: wav, mp3, flac, ogg",
        )

    if sample_rate not in EXPORT_SAMPLE_RATES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sample rate. Supported: {EXPORT_SAMPLE_RATES}",
        )

    if bit_depth not in EXPORT_BIT_DEPTHS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid bit depth. Supported: {EXPORT_BIT_DEPTHS}",
        )

    # Verify file exists
    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Create task record
    task = Task(
        file_id=file_id,
        task_type="export_region",
        status=TaskStatus.PENDING,
        parameters={
            "start_time": start_time,
            "end_time": end_time,
            "format": format,
            "sample_rate": sample_rate,
            "bit_depth": bit_depth,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = export_task.delay(
        str(file_id),
        str(task.id),
        start_time=start_time,
        end_time=end_time,
        format=format,
        sample_rate=sample_rate,
        bit_depth=bit_depth,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "file_id": str(file_id),
        "status": TaskStatus.PENDING,
        "message": "Region export task submitted",
    }


@router.post("/speaker/{speaker_id}", status_code=status.HTTP_202_ACCEPTED)
async def export_speaker(
    speaker_id: UUID,
    format: str = Query("wav", description="Export format"),
    sample_rate: int = Query(44100, description="Sample rate"),
    merge_segments: bool = Query(True, description="Merge all segments into one file"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Export all audio segments for a specific speaker.

    Can either merge all segments into a single file or export separately.
    """
    from app.db.models.speaker import Speaker
    from app.db.models.task import Task
    from workers.export_tasks import export_speaker as export_task

    # Verify speaker exists
    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
    if not speaker:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Speaker {speaker_id} not found",
        )

    # Create task record
    task = Task(
        task_type="export_speaker",
        status=TaskStatus.PENDING,
        parameters={
            "speaker_id": str(speaker_id),
            "format": format,
            "sample_rate": sample_rate,
            "merge_segments": merge_segments,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = export_task.delay(
        str(speaker_id),
        str(task.id),
        format=format,
        sample_rate=sample_rate,
        merge_segments=merge_segments,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "speaker_id": str(speaker_id),
        "status": TaskStatus.PENDING,
        "message": "Speaker export task submitted",
    }


@router.post("/event/{event_id}", status_code=status.HTTP_202_ACCEPTED)
async def export_event(
    event_id: UUID,
    format: str = Query("wav", description="Export format"),
    sample_rate: int = Query(44100, description="Sample rate"),
    padding: float = Query(0.5, ge=0, description="Padding in seconds around event"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Export audio for a specific sound event.

    Extracts the event with optional padding on both sides.
    """
    from app.db.models.sound_event import SoundEvent
    from app.db.models.task import Task
    from workers.export_tasks import export_event as export_task

    # Verify event exists
    event = db.query(SoundEvent).filter(SoundEvent.id == event_id).first()
    if not event:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found",
        )

    # Create task record
    task = Task(
        file_id=event.file_id,
        task_type="export_event",
        status=TaskStatus.PENDING,
        parameters={
            "event_id": str(event_id),
            "format": format,
            "sample_rate": sample_rate,
            "padding": padding,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = export_task.delay(
        str(event_id),
        str(task.id),
        format=format,
        sample_rate=sample_rate,
        padding=padding,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "event_id": str(event_id),
        "status": TaskStatus.PENDING,
        "message": "Event export task submitted",
    }


@router.post("/collection/{collection_id}", status_code=status.HTTP_202_ACCEPTED)
async def export_collection(
    collection_id: UUID,
    format: str = Query("wav", description="Export format"),
    include_analysis: bool = Query(True, description="Include analysis data in export"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Export an entire collection as a ZIP archive.

    Includes all audio files and optionally analysis data (diarization, events, etc.).
    """
    from app.db.models.collection import Collection
    from app.db.models.task import Task
    from workers.export_tasks import export_collection as export_task

    # Verify collection exists
    collection = db.query(Collection).filter(Collection.id == collection_id).first()
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    # Create task record
    task = Task(
        task_type="export_collection",
        status=TaskStatus.PENDING,
        parameters={
            "collection_id": str(collection_id),
            "format": format,
            "include_analysis": include_analysis,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = export_task.delay(
        str(collection_id),
        str(task.id),
        format=format,
        include_analysis=include_analysis,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "collection_id": str(collection_id),
        "status": TaskStatus.PENDING,
        "message": "Collection export task submitted",
    }


@router.post("/multi-region", status_code=status.HTTP_202_ACCEPTED)
async def export_multi_region(
    request: MultiRegionExportRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    Export a time region from multiple files simultaneously.

    Supports two modes:
    - "separate": exports each file's region individually, bundled in a ZIP
    - "mix": mixes all regions into a single audio file
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.collection import Collection
    from app.db.models.task import Task
    from workers.export_tasks import export_multi_region as export_task

    # Validate parameters
    if request.end_time <= request.start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be greater than start_time",
        )

    if request.format not in [
        ExportFormat.WAV,
        ExportFormat.MP3,
        ExportFormat.FLAC,
        ExportFormat.OGG,
    ]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid format. Supported: wav, mp3, flac, ogg",
        )

    if request.sample_rate not in EXPORT_SAMPLE_RATES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sample rate. Supported: {EXPORT_SAMPLE_RATES}",
        )

    if request.mode not in ("separate", "mix"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid mode. Supported: separate, mix",
        )

    if not request.file_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="file_ids must not be empty",
        )

    # Verify all files exist
    audio_files = db.query(AudioFile).filter(AudioFile.id.in_(request.file_ids)).all()
    if len(audio_files) != len(request.file_ids):
        found_ids = {str(f.id) for f in audio_files}
        missing = [str(fid) for fid in request.file_ids if str(fid) not in found_ids]
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Files not found: {missing}",
        )

    # Look up alignment offsets from the first file's collection
    alignments = []
    first_file = audio_files[0]
    if first_file.collection_id:
        collection = db.query(Collection).filter(Collection.id == first_file.collection_id).first()
        if collection and collection.collection_metadata:
            alignments = collection.collection_metadata.get("alignments", [])

    # Create task record
    task = Task(
        task_type="export_multi_region",
        status=TaskStatus.PENDING,
        parameters={
            "file_ids": [str(fid) for fid in request.file_ids],
            "start_time": request.start_time,
            "end_time": request.end_time,
            "format": request.format,
            "mode": request.mode,
            "sample_rate": request.sample_rate,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = export_task.delay(
        [str(fid) for fid in request.file_ids],
        str(task.id),
        start_time=request.start_time,
        end_time=request.end_time,
        format=request.format,
        mode=request.mode,
        sample_rate=request.sample_rate,
        alignments=alignments,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "file_ids": [str(fid) for fid in request.file_ids],
        "status": TaskStatus.PENDING,
        "message": "Multi-region export task submitted",
    }


@router.get("/separation-region")
async def export_separation_region(
    task_id: UUID = Query(..., description="Separation task ID"),
    mode: str = Query(..., description="Audio mode: extracted or residual"),
    start_time: float = Query(..., ge=0, description="Start time in seconds"),
    end_time: float = Query(..., gt=0, description="End time in seconds"),
    format: str = Query("wav", description="Export format"),
    sample_rate: int = Query(44100, description="Sample rate"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Export a time region from a separation result.

    Downloads the separated audio from storage, extracts the specified
    region, and streams it back as a direct download. No task queue needed.
    """
    import os
    import tempfile

    from starlette.background import BackgroundTask

    from app.db.models.task import Task
    from app.services.export_service import export_service
    from app.services.minio_service import minio_service

    if end_time <= start_time:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="end_time must be greater than start_time",
        )

    if mode not in ("extracted", "residual"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="mode must be 'extracted' or 'residual'",
        )

    if format not in (ExportFormat.WAV, ExportFormat.MP3, ExportFormat.FLAC, ExportFormat.OGG):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid format. Supported: wav, mp3, flac, ogg",
        )

    if sample_rate not in EXPORT_SAMPLE_RATES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid sample rate. Supported: {EXPORT_SAMPLE_RATES}",
        )

    # Look up the separation task
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Separation task {task_id} not found",
        )

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Separation task not completed. Status: {task.status}",
        )

    # Get the MinIO path for the requested mode
    result = task.result or {}
    output_paths = result.get("output_paths", {})
    minio_path = output_paths.get(mode)
    if not minio_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No {mode} audio found for this separation",
        )

    # Download, extract region, and stream back
    temp_dir = tempfile.mkdtemp()
    temp_input = os.path.join(temp_dir, "source.wav")
    output_filename = f"{mode}_{start_time:.1f}-{end_time:.1f}.{format}"
    temp_output = os.path.join(temp_dir, output_filename)

    def cleanup():
        import shutil

        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)

    try:
        minio_service.download_file(
            settings.MINIO_BUCKET_EXPORTS,
            minio_path,
            temp_input,
        )

        export_service.extract_region(
            temp_input,
            temp_output,
            start_time,
            end_time,
            sample_rate,
        )

        # Determine content type
        content_types = {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "flac": "audio/flac",
            "ogg": "audio/ogg",
        }
        content_type = content_types.get(format, "application/octet-stream")

        return StreamingResponse(
            open(temp_output, "rb"),  # noqa: SIM115
            media_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{sanitize_filename(output_filename)}"'
            },
            background=BackgroundTask(cleanup),
        )
    except HTTPException:
        cleanup()
        raise
    except Exception as e:
        cleanup()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export separation region: {e!s}",
        )


@router.get("/download/{task_id}")
async def download_export(
    task_id: UUID,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Download the result of a completed export task.
    """
    from app.db.models.task import Task
    from app.services.minio_service import minio_service

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    if task.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task not completed. Current status: {task.status}",
        )

    # Get result file path from task result
    if not task.result or "output_path" not in task.result:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export result not found",
        )

    output_path = task.result["output_path"]
    filename = task.result.get("filename", "export")

    try:
        file_data = minio_service.get_file(
            settings.MINIO_BUCKET_EXPORTS,
            output_path,
        )

        # Determine content type
        if output_path.endswith(".zip"):
            content_type = "application/zip"
        elif output_path.endswith(".wav"):
            content_type = "audio/wav"
        elif output_path.endswith(".mp3"):
            content_type = "audio/mpeg"
        elif output_path.endswith(".flac"):
            content_type = "audio/flac"
        else:
            content_type = "application/octet-stream"

        return StreamingResponse(
            file_data,
            media_type=content_type,
            headers={
                "Content-Disposition": f'attachment; filename="{sanitize_filename(filename)}"'
            },
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve export file: {e!s}",
        )
