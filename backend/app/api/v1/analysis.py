"""
Analysis API Endpoints

Audio analysis operations including diarization, event detection,
source separation, enhancement, and feature extraction.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.constants import TaskStatus
from app.db.session import get_db
from app.schemas.analysis import (
    DiarizationRequest,
    DiarizationResponse,
    EnhancementRequest,
    EnhancementResponse,
    EventDetectionRequest,
    EventDetectionResponse,
    FeatureExtractionRequest,
    FeatureExtractionResponse,
    SeparationRequest,
    SeparationResponse,
    SpeakerClusteringRequest,
    SpeakerClusteringResponse,
)

router = APIRouter()


@router.post(
    "/diarize/{file_id}", response_model=DiarizationResponse, status_code=status.HTTP_202_ACCEPTED
)
async def diarize_audio(
    file_id: UUID,
    request: DiarizationRequest,
    db: Session = Depends(get_db),
) -> DiarizationResponse:
    """
    Start speaker diarization for an audio file.

    Uses PyAnnote v4 for speaker diarization with overlap detection.
    Returns a task ID for tracking progress.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.gpu_tasks import diarize_audio as diarize_task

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
        task_type="diarization",
        status=TaskStatus.PENDING,
        parameters={
            "min_speakers": request.min_speakers,
            "max_speakers": request.max_speakers,
            "num_speakers": request.num_speakers,
            "extract_embeddings": request.extract_embeddings,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = diarize_task.delay(
        str(file_id),
        str(task.id),
        min_speakers=request.min_speakers,
        max_speakers=request.max_speakers,
        num_speakers=request.num_speakers,
        extract_embeddings=request.extract_embeddings,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return DiarizationResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="Diarization task submitted",
    )


@router.post(
    "/detect-events/{file_id}",
    response_model=EventDetectionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def detect_sound_events(
    file_id: UUID,
    request: EventDetectionRequest,
    db: Session = Depends(get_db),
) -> EventDetectionResponse:
    """
    Start sound event detection for an audio file.

    Uses YAMNet for 521-class sound event detection and optionally
    CLAP for custom zero-shot classification.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.gpu_tasks import detect_sound_events as detect_task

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
        task_type="event_detection",
        status=TaskStatus.PENDING,
        parameters={
            "confidence_threshold": request.confidence_threshold,
            "use_clap": request.use_clap,
            "custom_categories": request.custom_categories,
            "min_duration": request.min_duration,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = detect_task.delay(
        str(file_id),
        str(task.id),
        confidence_threshold=request.confidence_threshold,
        use_clap=request.use_clap,
        custom_categories=request.custom_categories,
        min_duration=request.min_duration,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return EventDetectionResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="Event detection task submitted",
    )


@router.post(
    "/separate/{file_id}", response_model=SeparationResponse, status_code=status.HTTP_202_ACCEPTED
)
async def separate_sources(
    file_id: UUID,
    request: SeparationRequest,
    db: Session = Depends(get_db),
) -> SeparationResponse:
    """
    Start source separation for an audio file.

    Uses Demucs for stem separation (drums, bass, vocals, other)
    or SAM Audio for text-guided separation.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.gpu_tasks import separate_sources as separate_task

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
        task_type="separation",
        status=TaskStatus.PENDING,
        parameters={
            "model": request.model,
            "stems": request.stems,
            "text_prompt": request.text_prompt,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = separate_task.delay(
        str(file_id),
        str(task.id),
        model=request.model,
        stems=request.stems,
        text_prompt=request.text_prompt,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return SeparationResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="Source separation task submitted",
    )


@router.post(
    "/enhance/{file_id}", response_model=EnhancementResponse, status_code=status.HTTP_202_ACCEPTED
)
async def enhance_audio(
    file_id: UUID,
    request: EnhancementRequest,
    db: Session = Depends(get_db),
) -> EnhancementResponse:
    """
    Start audio enhancement for a file.

    Uses DeepFilterNet for noise reduction and speech enhancement.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.gpu_tasks import enhance_audio as enhance_task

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
        task_type="enhancement",
        status=TaskStatus.PENDING,
        parameters={
            "noise_reduction": request.noise_reduction,
            "atten_limit": request.atten_limit,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = enhance_task.delay(
        str(file_id),
        str(task.id),
        noise_reduction=request.noise_reduction,
        atten_limit=request.atten_limit,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return EnhancementResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="Audio enhancement task submitted",
    )


@router.post(
    "/features/{file_id}",
    response_model=FeatureExtractionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def extract_features(
    file_id: UUID,
    request: FeatureExtractionRequest,
    db: Session = Depends(get_db),
) -> FeatureExtractionResponse:
    """
    Start audio feature extraction for a file.

    Uses Essentia for comprehensive audio feature analysis including
    spectral, temporal, and rhythm features.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.cpu_tasks import extract_audio_features as features_task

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
        task_type="feature_extraction",
        status=TaskStatus.PENDING,
        parameters={
            "features": request.features,
            "frame_size": request.frame_size,
            "hop_size": request.hop_size,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = features_task.delay(
        str(file_id),
        str(task.id),
        features=request.features,
        frame_size=request.frame_size,
        hop_size=request.hop_size,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return FeatureExtractionResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="Feature extraction task submitted",
    )


@router.post(
    "/cluster-speakers",
    response_model=SpeakerClusteringResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def cluster_speakers(
    request: SpeakerClusteringRequest,
    db: Session = Depends(get_db),
) -> SpeakerClusteringResponse:
    """
    Start cross-file speaker clustering.

    Clusters speakers across multiple files or a collection
    to identify the same speaker appearing in different recordings.
    """
    from app.db.models.task import Task
    from workers.cpu_tasks import cluster_speakers as cluster_task

    # Create task record
    task = Task(
        task_type="speaker_clustering",
        status=TaskStatus.PENDING,
        parameters={
            "collection_id": str(request.collection_id) if request.collection_id else None,
            "file_ids": [str(f) for f in request.file_ids] if request.file_ids else None,
            "threshold": request.threshold,
            "method": request.method,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = cluster_task.delay(
        str(task.id),
        collection_id=str(request.collection_id) if request.collection_id else None,
        file_ids=[str(f) for f in request.file_ids] if request.file_ids else None,
        threshold=request.threshold,
        method=request.method,
    )

    # Update task with Celery task ID
    task.celery_task_id = celery_task.id
    db.commit()

    return SpeakerClusteringResponse(
        task_id=task.id,
        status=TaskStatus.PENDING,
        message="Speaker clustering task submitted",
    )


@router.get("/diarization/{file_id}/results")
async def get_diarization_results(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get diarization results for a file.

    Returns all speaker segments and overlap regions.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.speaker_segment import SpeakerSegment

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    segments = db.query(SpeakerSegment).filter(SpeakerSegment.file_id == file_id).all()

    return {
        "file_id": str(file_id),
        "segments": [
            {
                "id": str(s.id),
                "speaker_id": str(s.speaker_id),
                "start": s.start_time,
                "end": s.end_time,
                "confidence": s.confidence,
            }
            for s in segments
        ],
        "total_segments": len(segments),
    }


@router.get("/events/{file_id}/results")
async def get_event_detection_results(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get sound event detection results for a file.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    events = db.query(SoundEvent).filter(SoundEvent.file_id == file_id).all()

    return {
        "file_id": str(file_id),
        "events": [
            {
                "id": str(e.id),
                "label": e.label,
                "category": e.category,
                "start": e.start_time,
                "end": e.end_time,
                "confidence": e.confidence,
            }
            for e in events
        ],
        "total_events": len(events),
    }
