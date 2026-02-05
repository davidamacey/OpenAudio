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


def get_file_extension(filename: str) -> str:
    """Get file extension in lowercase."""
    return os.path.splitext(filename)[1].lower()


def is_allowed_file(filename: str) -> bool:
    """Check if file extension is allowed."""
    ext = get_file_extension(filename)
    return ext in settings.ALLOWED_AUDIO_EXTENSIONS + settings.ALLOWED_VIDEO_EXTENSIONS


@router.post("/", response_model=AudioFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_file(
    file: UploadFile = File(..., description="Audio or video file to upload"),
    collection_id: UUID | None = Form(None, description="Collection to add file to"),
    name: str | None = Form(None, description="Custom name for the file"),
    db: Session = Depends(get_db),
) -> AudioFileResponse:
    """
    Upload an audio or video file.

    Supports WAV, MP3, FLAC, OGG, M4A, AAC, WMA audio formats
    and MP4, MKV, AVI, MOV, WEBM video formats.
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

    # Generate unique file ID
    file_id = uuid4()
    file_ext = get_file_extension(file.filename)
    storage_filename = f"{file_id}{file_ext}"

    # Create temp directory if needed
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    temp_path = os.path.join(settings.UPLOAD_DIR, storage_filename)

    try:
        # Save file temporarily
        async with aiofiles.open(temp_path, "wb") as out_file:
            content = await file.read()
            await out_file.write(content)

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

        # Create database record
        audio_file = AudioFile(
            id=file_id,
            name=name or file.filename,
            original_filename=file.filename,
            storage_path=minio_path,
            file_size=file_size,
            file_format=file_ext.lstrip("."),
            duration=duration,
            sample_rate=sample_rate,
            channels=channels,
            collection_id=collection_id,
        )
        db.add(audio_file)
        db.commit()
        db.refresh(audio_file)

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
        audio_file.metadata = file_data.metadata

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
