"""
Files API Endpoints

File upload and management operations.
"""

import logging
import os
from uuid import UUID, uuid4

import aiofiles
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from imohash import hashfile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.file import (
    AudioFileResponse,
    AudioFileUpdate,
    AudioFileWithAnalysis,
)
from app.services.minio_service import minio_service

logger = logging.getLogger(__name__)

router = APIRouter()


class PrepareUploadRequest(BaseModel):
    """Request body for prepare upload endpoint."""

    filename: str
    file_size: int
    content_type: str
    file_hash: str | None = None
    collection_id: str | None = None


class PrepareUploadResponse(BaseModel):
    """Response from prepare upload endpoint."""

    file_id: str
    is_duplicate: bool


def get_file_extension(filename: str) -> str:
    """Get file extension in lowercase."""
    return os.path.splitext(filename)[1].lower()


def is_allowed_file(filename: str) -> bool:
    """Check if file extension is allowed."""
    ext = get_file_extension(filename)
    return ext in settings.ALLOWED_AUDIO_EXTENSIONS + settings.ALLOWED_VIDEO_EXTENSIONS


@router.post("/prepare", response_model=PrepareUploadResponse)
async def prepare_upload(
    request: PrepareUploadRequest,
    db: Session = Depends(get_db),
) -> PrepareUploadResponse:
    """
    Prepare for a file upload by checking for duplicates.

    If a file hash is provided and a duplicate exists, returns the existing file ID.
    Otherwise, returns a new file ID to use for the upload.

    Note: The backend always re-verifies with imohash on actual upload,
    so this is an early check to avoid unnecessary transfers.
    """
    from app.db.models.audio_file import AudioFile

    # Check for duplicate by hash (client-provided, may be SHA-256 or imohash)
    if request.file_hash:
        hash_value = request.file_hash

        existing_file = db.query(AudioFile).filter(AudioFile.file_hash == hash_value).first()

        if existing_file:
            logger.info(
                f"Duplicate file detected in prepare: {request.filename} -> {existing_file.id}"
            )
            return PrepareUploadResponse(
                file_id=str(existing_file.id),
                is_duplicate=True,
            )

    # No duplicate found - generate new file ID
    new_file_id = uuid4()
    logger.info(f"Prepared upload for new file: {request.filename} (ID: {new_file_id})")

    return PrepareUploadResponse(
        file_id=str(new_file_id),
        is_duplicate=False,
    )


@router.post("/", response_model=AudioFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(..., description="Audio or video file to upload"),
    collection_id: UUID | None = Form(None, description="Collection to add file to"),
    name: str | None = Form(None, description="Custom name for the file"),
    file_hash: str | None = Form(None, description="SHA-256 hash for duplicate detection"),
    file_id: str | None = Form(None, description="Pre-generated file ID from prepare endpoint"),
    db: Session = Depends(get_db),
) -> AudioFileResponse:
    """
    Upload an audio or video file.

    Supports WAV, MP3, FLAC, OGG, M4A, AAC, WMA audio formats
    and MP4, MKV, AVI, MOV, WEBM video formats.

    Duplicate detection uses imohash (fast sampling-based file hashing).
    The backend always computes the hash server-side to prevent duplicates
    regardless of whether the frontend sends a hash.
    """
    from app.db.models.audio_file import AudioFile

    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )

    if not is_allowed_file(file.filename):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not allowed. Allowed: {settings.ALLOWED_AUDIO_EXTENSIONS + settings.ALLOWED_VIDEO_EXTENSIONS}",
        )

    # Use provided file_id or generate new one
    if file_id:
        try:
            upload_file_id = UUID(file_id)
        except ValueError:
            upload_file_id = uuid4()
    else:
        upload_file_id = uuid4()

    file_ext = get_file_extension(file.filename)
    storage_filename = f"{upload_file_id}{file_ext}"

    # Create temp directory if needed
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    temp_path = os.path.join(settings.UPLOAD_DIR, storage_filename)

    try:
        # Save file temporarily so we can hash it with imohash
        content = await file.read()
        async with aiofiles.open(temp_path, "wb") as out_file:
            await out_file.write(content)

        # Compute imohash (fast sampling-based hash, works on file path)
        computed_hash = hashfile(temp_path, hexdigest=True)

        # Check for duplicate by hash
        existing_file = db.query(AudioFile).filter(AudioFile.file_hash == computed_hash).first()

        if existing_file:
            logger.info(
                f"Duplicate file detected: {file.filename} -> existing {existing_file.id} "
                f"(imohash: {computed_hash[:16]}...)"
            )
            # Clean up temp file since we're not keeping it
            os.remove(temp_path)
            response = AudioFileResponse.model_validate(existing_file)
            response.is_duplicate = True
            return response  # type: ignore[no-any-return]

        # Get file size
        file_size = os.path.getsize(temp_path)

        # Check file size limit
        max_size = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
        if file_size > max_size:
            os.remove(temp_path)
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large. Maximum size: {settings.MAX_UPLOAD_SIZE_MB}MB",
            )

        # Upload to MinIO
        minio_path = minio_service.upload_file(
            temp_path,
            settings.MINIO_BUCKET_AUDIO,
            storage_filename,
        )

        # Get audio metadata
        duration = None
        sample_rate = None
        channels = None

        try:
            import soundfile as sf

            info = sf.info(temp_path)
            duration = info.duration
            sample_rate = info.samplerate
            channels = info.channels
        except Exception as e:
            # May fail for video files, that's ok
            logger.debug(f"Could not extract audio metadata: {e}")

        # Create database record with imohash
        audio_file = AudioFile(
            id=upload_file_id,
            name=name or file.filename,
            original_filename=file.filename,
            storage_path=minio_path,
            file_size=file_size,
            file_format=file_ext.lstrip("."),
            duration=duration,
            sample_rate=sample_rate,
            channels=channels,
            collection_id=collection_id,
            file_hash=computed_hash,
        )
        db.add(audio_file)
        db.commit()
        db.refresh(audio_file)

        # Trigger automatic processing if enabled
        if settings.AUTO_PROCESS_ON_UPLOAD:
            from app.core.constants import TaskStatus
            from app.db.models.task import Task

            # Event detection for immediate labeling
            if settings.AUTO_DETECT_EVENTS:
                model = settings.AUTO_EVENT_DETECTION_MODEL

                event_task = Task(
                    file_id=upload_file_id,
                    task_type="event_detection",
                    status=TaskStatus.PENDING,
                    parameters={"model": model, "auto_triggered": True},
                )
                db.add(event_task)
                db.commit()
                db.refresh(event_task)

                try:
                    # Route to appropriate task based on model
                    if model == "beats":
                        from workers.gpu_tasks import detect_events_beats

                        celery_task = detect_events_beats.delay(
                            str(upload_file_id), str(event_task.id)
                        )
                    elif model == "ast":
                        from workers.gpu_tasks import detect_events_ast

                        celery_task = detect_events_ast.delay(
                            str(upload_file_id), str(event_task.id)
                        )
                    else:  # yamnet (default)
                        from workers.gpu_tasks import detect_sound_events

                        celery_task = detect_sound_events.delay(
                            str(upload_file_id), str(event_task.id)
                        )

                    event_task.celery_task_id = celery_task.id
                    db.commit()
                    logger.info(f"Auto-started {model} event detection for file {upload_file_id}")
                except Exception as e:
                    logger.warning(
                        f"Failed to dispatch event detection task for file {upload_file_id}: {e}"
                    )
                    event_task.status = TaskStatus.FAILED
                    event_task.error = f"Task dispatch failed: {e}"
                    db.commit()

                # Also run BEATs event detection alongside the primary model
                if model != "beats":
                    beats_event_task = Task(
                        file_id=upload_file_id,
                        task_type="event_detection",
                        status=TaskStatus.PENDING,
                        parameters={"model": "beats", "auto_triggered": True},
                    )
                    db.add(beats_event_task)
                    db.commit()
                    db.refresh(beats_event_task)

                    try:
                        from workers.gpu_tasks import detect_events_beats

                        celery_task = detect_events_beats.delay(
                            str(upload_file_id), str(beats_event_task.id)
                        )
                        beats_event_task.celery_task_id = celery_task.id
                        db.commit()
                        logger.info(f"Auto-started BEATs event detection for file {upload_file_id}")
                    except Exception as e:
                        logger.warning(
                            f"Failed to dispatch BEATs task for file {upload_file_id}: {e}"
                        )
                        beats_event_task.status = TaskStatus.FAILED
                        beats_event_task.error = f"Task dispatch failed: {e}"
                        db.commit()

                # Also run AST event detection alongside the primary model
                if model != "ast":
                    ast_event_task = Task(
                        file_id=upload_file_id,
                        task_type="event_detection",
                        status=TaskStatus.PENDING,
                        parameters={"model": "ast", "auto_triggered": True},
                    )
                    db.add(ast_event_task)
                    db.commit()
                    db.refresh(ast_event_task)

                    try:
                        from workers.gpu_tasks import detect_events_ast

                        celery_task = detect_events_ast.delay(
                            str(upload_file_id), str(ast_event_task.id)
                        )
                        ast_event_task.celery_task_id = celery_task.id
                        db.commit()
                        logger.info(f"Auto-started AST event detection for file {upload_file_id}")
                    except Exception as e:
                        logger.warning(
                            f"Failed to dispatch AST task for file {upload_file_id}: {e}"
                        )
                        ast_event_task.status = TaskStatus.FAILED
                        ast_event_task.error = f"Task dispatch failed: {e}"
                        db.commit()

            # Speaker diarization
            if settings.AUTO_DIARIZATION:
                from workers.gpu_tasks import diarize_audio

                diarization_task = Task(
                    file_id=upload_file_id,
                    task_type="diarization",
                    status=TaskStatus.PENDING,
                    parameters={
                        "extract_embeddings": True,
                        "auto_triggered": True,
                    },
                )
                db.add(diarization_task)
                db.commit()
                db.refresh(diarization_task)

                try:
                    celery_task = diarize_audio.delay(
                        str(upload_file_id),
                        str(diarization_task.id),
                        extract_embeddings=True,
                    )
                    diarization_task.celery_task_id = celery_task.id
                    db.commit()
                    logger.info(f"Auto-started diarization for file {upload_file_id}")
                except Exception as e:
                    logger.warning(
                        f"Failed to dispatch diarization task for file {upload_file_id}: {e}"
                    )
                    diarization_task.status = TaskStatus.FAILED
                    diarization_task.error = f"Task dispatch failed: {e}"
                    db.commit()

            # Emotion detection
            if settings.AUTO_EMOTION_DETECTION:
                from workers.gpu_tasks import detect_emotions

                emotion_task = Task(
                    file_id=upload_file_id,
                    task_type="emotion_detection",
                    status=TaskStatus.PENDING,
                    parameters={"auto_triggered": True},
                )
                db.add(emotion_task)
                db.commit()
                db.refresh(emotion_task)

                try:
                    celery_task = detect_emotions.delay(str(upload_file_id), str(emotion_task.id))
                    emotion_task.celery_task_id = celery_task.id
                    db.commit()
                    logger.info(f"Auto-started emotion detection for file {upload_file_id}")
                except Exception as e:
                    logger.warning(
                        f"Failed to dispatch emotion detection task for file {upload_file_id}: {e}"
                    )
                    emotion_task.status = TaskStatus.FAILED
                    emotion_task.error = f"Task dispatch failed: {e}"
                    db.commit()

            # VAD (Voice Activity Detection)
            if settings.AUTO_VAD:
                from workers.cpu_tasks import detect_voice_activity

                vad_task = Task(
                    file_id=upload_file_id,
                    task_type="vad",
                    status=TaskStatus.PENDING,
                    parameters={"auto_triggered": True},
                )
                db.add(vad_task)
                db.commit()
                db.refresh(vad_task)

                try:
                    celery_task = detect_voice_activity.delay(str(upload_file_id), str(vad_task.id))
                    vad_task.celery_task_id = celery_task.id
                    db.commit()
                    logger.info(f"Auto-started VAD for file {upload_file_id}")
                except Exception as e:
                    logger.warning(f"Failed to dispatch VAD task for file {upload_file_id}: {e}")
                    vad_task.status = TaskStatus.FAILED
                    vad_task.error = f"Task dispatch failed: {e}"
                    db.commit()

        return AudioFileResponse.model_validate(audio_file)  # type: ignore[no-any-return]

    finally:
        # Clean up temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)


@router.get("/", response_model=list[AudioFileResponse])
async def list_files(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum items to return"),
    collection_id: UUID | None = Query(None, description="Filter by collection"),
    search: str | None = Query(None, description="Search term for name"),
    db: Session = Depends(get_db),
) -> list[AudioFileResponse]:
    """
    List all audio files.

    Supports pagination, collection filtering, and search.
    """
    from app.db.models.audio_file import AudioFile

    query = db.query(AudioFile)

    if collection_id:
        query = query.filter(AudioFile.collection_id == collection_id)

    if search:
        query = query.filter(AudioFile.name.ilike(f"%{search}%"))

    query = query.order_by(AudioFile.created_at.desc())
    files = query.offset(skip).limit(limit).all()

    return [AudioFileResponse.model_validate(f) for f in files]


@router.get("/{file_id}", response_model=AudioFileWithAnalysis)
async def get_file(
    file_id: UUID,
    include_analysis: bool = Query(True, description="Include analysis results"),
    db: Session = Depends(get_db),
) -> AudioFileWithAnalysis:
    """
    Get file details by ID.

    Optionally includes all analysis results.
    """
    from app.db.models.audio_file import AudioFile

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    response = AudioFileWithAnalysis.model_validate(audio_file)
    if not include_analysis:
        response.speakers = []
        response.segments = []
        response.events = []

    return response  # type: ignore[no-any-return]


@router.put("/{file_id}", response_model=AudioFileResponse)
async def update_file(
    file_id: UUID,
    file_data: AudioFileUpdate,
    db: Session = Depends(get_db),
) -> AudioFileResponse:
    """
    Update file metadata.
    """
    from app.db.models.audio_file import AudioFile

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Update fields
    if file_data.name is not None:
        audio_file.name = file_data.name
    if file_data.collection_id is not None:
        audio_file.collection_id = file_data.collection_id
    if file_data.metadata is not None:
        audio_file.file_metadata = file_data.metadata

    db.commit()
    db.refresh(audio_file)

    return AudioFileResponse.model_validate(audio_file)  # type: ignore[no-any-return]


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_file(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    """
    Delete a file and all associated data.
    """
    from app.db.models.audio_file import AudioFile

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Delete from MinIO
    try:
        minio_service.delete_file(
            settings.MINIO_BUCKET_AUDIO,
            os.path.basename(audio_file.storage_path),
        )
    except Exception as e:
        # Continue even if MinIO delete fails
        logger.warning(f"Failed to delete file from MinIO: {e}")

    # Delete database record (cascade will handle related records)
    db.delete(audio_file)
    db.commit()


@router.get("/{file_id}/download")
async def download_file(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """
    Download the original file.
    """
    from app.db.models.audio_file import AudioFile

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Get file from MinIO
    try:
        file_data = minio_service.get_file(
            settings.MINIO_BUCKET_AUDIO,
            os.path.basename(audio_file.storage_path),
        )

        return StreamingResponse(
            file_data,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{audio_file.original_filename}"'
            },
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve file: {e!s}",
        )


@router.get("/{file_id}/stream-url")
async def get_stream_url(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get a presigned URL for streaming/playing the audio file.

    Returns a time-limited URL that the browser can use directly.
    """
    from app.db.models.audio_file import AudioFile

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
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


@router.get("/{file_id}/processing-status")
async def get_processing_status(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get processing status for all tasks associated with a file.

    Returns the status of each analysis task (VAD, diarization, events, etc.)
    with real-time progress from the database and Celery task state.
    Includes step descriptions and model names for UI display.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    all_tasks = (
        db.query(Task).filter(Task.file_id == file_id).order_by(Task.created_at.desc()).all()
    )

    if not all_tasks:
        return {
            "file_id": str(file_id),
            "pipeline_status": "idle",
            "overall_progress": 0,
            "tasks": [],
        }

    # Deduplicate: keep only the best task per (task_type, model) combination.
    # Ordered by created_at desc. For each key, prefer the latest active/completed
    # task over a failed dispatch (e.g. broker unavailable).
    best_tasks: dict = {}
    for t in all_tasks:
        params = t.parameters or {}
        model = params.get("model", "")
        # For separation tasks, also include text_prompt to keep different prompts
        prompt = params.get("text_prompt", "") if t.task_type == "separation" else ""
        key = f"{t.task_type}:{model}:{prompt}"
        if key not in best_tasks:
            best_tasks[key] = t
        elif best_tasks[key].status == "failed" and t.status != "failed":
            # Replace a failed task with a successful/pending one
            best_tasks[key] = t
    tasks: list = list(best_tasks.values())

    # Check Celery task state for pending/queued tasks
    celery_states = {}
    try:
        from app.core.celery import celery_app

        for t in tasks:
            if t.celery_task_id and t.status in ("pending", "queued"):
                result = celery_app.AsyncResult(t.celery_task_id)
                celery_states[t.celery_task_id] = result.state
    except Exception:
        logger.debug("Could not check Celery task states (broker may be unavailable)")

    # Friendly labels for task types
    type_labels = {
        "vad": "Voice Activity Detection",
        "diarization": "Speaker Diarization",
        "event_detection": "Sound Event Detection",
        "emotion_detection": "Emotion Detection",
        "separation": "Source Separation",
        "feature_extraction": "Audio Features",
        "enhancement": "Audio Enhancement",
        "transcription": "Transcription",
    }

    # Model info from task parameters
    model_labels = {
        "yamnet": "YAMNet",
        "beats": "BEATs",
        "ast": "AST",
        "sam_audio": "SAM Audio",
        "pyannote": "PyAnnote v4",
        "silero": "Silero VAD",
        "emotion2vec": "Emotion2Vec+",
        "deepfilter": "DeepFilterNet",
    }

    task_list = []
    for t in tasks:
        # Determine effective status (check Celery if DB says pending)
        effective_status = t.status
        if t.celery_task_id and t.status in ("pending", "queued"):
            celery_state = celery_states.get(t.celery_task_id, "PENDING")
            if celery_state == "STARTED":
                effective_status = "processing"
            elif celery_state == "FAILURE":
                effective_status = "failed"

        # Extract model name from parameters
        params = t.parameters or {}
        model = params.get("model", "")
        model_label = model_labels.get(model, "")

        # Default model labels for known task types
        if not model_label:
            default_models = {
                "diarization": "PyAnnote v4",
                "vad": "Silero VAD",
                "emotion_detection": "Emotion2Vec+",
            }
            model_label = default_models.get(t.task_type, "")

        # Extract result summary if completed
        result_summary = None
        if t.result and effective_status == "completed":
            r = t.result
            if t.task_type == "diarization":
                result_summary = (
                    f"{r.get('speaker_count', 0)} speakers, {r.get('segment_count', 0)} segments"
                )
            elif t.task_type == "event_detection":
                result_summary = f"{r.get('event_count', 0)} events detected"
            elif t.task_type == "vad":
                result_summary = f"{r.get('speech_segments', 0)} speech segments"
            elif t.task_type == "emotion_detection":
                result_summary = f"{r.get('segment_count', 0)} emotion segments"
            elif t.task_type == "separation":
                prompt = (t.parameters or {}).get("text_prompt", "")
                duration = r.get("audio_duration", 0)
                result_summary = f'Separated "{prompt}" from {duration:.0f}s audio'

        # Progress message (stored in result.message during processing)
        progress_message = None
        if effective_status == "processing" and t.result and isinstance(t.result, dict):
            progress_message = t.result.get("message")

        # Text prompt for separation tasks
        text_prompt = None
        if t.task_type == "separation" and params:
            text_prompt = params.get("text_prompt")

        task_list.append(
            {
                "id": str(t.id),
                "type": t.task_type,
                "type_label": type_labels.get(t.task_type, t.task_type),
                "status": effective_status,
                "progress": t.progress if t.progress is not None else 0,
                "model": model_label,
                "result_summary": result_summary,
                "error": t.error if t.error else None,
                "message": progress_message,
                "text_prompt": text_prompt,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "started_at": t.started_at.isoformat() if t.started_at else None,
                "completed_at": t.completed_at.isoformat() if t.completed_at else None,
            }
        )

    all_done = all(t["status"] in ("completed", "failed", "cancelled") for t in task_list)
    any_running = any(
        t["status"] in ("pending", "queued", "processing", "running") for t in task_list
    )
    any_failed = any(t["status"] == "failed" for t in task_list)

    if all_done:
        pipeline_status = "completed"
    elif any_running:
        pipeline_status = "processing"
    else:
        pipeline_status = "idle"

    # Weight progress: completed=100, failed=100 (done), processing=actual, pending=0
    progress_values = []
    for t in task_list:
        if t["status"] in ("completed", "failed", "cancelled"):
            progress_values.append(100)
        else:
            progress_values.append(t["progress"])

    overall_progress = sum(progress_values) / len(progress_values) if progress_values else 0

    return {
        "file_id": str(file_id),
        "pipeline_status": pipeline_status,
        "overall_progress": round(overall_progress, 1),
        "total_tasks": len(task_list),
        "completed_tasks": sum(1 for t in task_list if t["status"] == "completed"),
        "failed_tasks": sum(1 for t in task_list if t["status"] == "failed"),
        "has_errors": any_failed,
        "tasks": task_list,
    }


@router.get("/{file_id}/waveform")
async def get_waveform_data(
    file_id: UUID,
    samples: int = Query(1000, ge=100, le=10000, description="Number of waveform samples"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Get waveform data for visualization.

    Returns downsampled amplitude data suitable for drawing waveforms.
    """
    from app.db.models.audio_file import AudioFile

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Download file temporarily
    temp_path = os.path.join(settings.UPLOAD_DIR, f"waveform_{file_id}.tmp")

    try:
        minio_service.download_file(
            settings.MINIO_BUCKET_AUDIO,
            os.path.basename(audio_file.storage_path),
            temp_path,
        )

        import numpy as np
        import soundfile as sf

        # Read audio
        audio_data, _sr = sf.read(temp_path)

        # Convert to mono if stereo
        if len(audio_data.shape) > 1:
            audio_data = np.mean(audio_data, axis=1)

        # Downsample for waveform
        chunk_size = len(audio_data) // samples
        if chunk_size > 0:
            waveform = []
            for i in range(samples):
                start = i * chunk_size
                end = start + chunk_size
                chunk = audio_data[start:end]
                waveform.append(
                    {
                        "min": float(np.min(chunk)),
                        "max": float(np.max(chunk)),
                    }
                )
        else:
            waveform = [{"min": float(x), "max": float(x)} for x in audio_data[:samples]]

        return {
            "file_id": str(file_id),
            "samples": len(waveform),
            "duration": audio_file.duration,
            "sample_rate": audio_file.sample_rate,
            "waveform": waveform,
        }

    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)
