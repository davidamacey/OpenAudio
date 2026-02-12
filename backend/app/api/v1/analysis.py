"""
Analysis API Endpoints

Audio analysis operations including diarization, event detection,
source separation, enhancement, and feature extraction.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import TaskStatus
from app.db.session import get_db

logger = logging.getLogger(__name__)
from app.schemas.analysis import (
    DiarizationRequest,
    DiarizationResponse,
    EmotionDetectionRequest,
    EmotionDetectionResponse,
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
    VadRequest,
    VadResponse,
)

router = APIRouter()


@router.get("/models")
async def get_available_models(
    type: str | None = Query(None, description="Filter by model type"),
) -> list[dict]:
    """
    List available ML models.

    Optionally filter by type (e.g. event_detection, diarization).
    """
    models = [
        {
            "id": "yamnet",
            "name": "YAMNet",
            "description": "Google YAMNet - 521-class AudioSet detection",
            "type": "event_detection",
            "version": "1.0",
            "capabilities": ["sound_events"],
            "isDefault": True,
        },
        {
            "id": "beats",
            "name": "BEATs",
            "description": "Microsoft BEATs - 527-class AudioSet detection",
            "type": "event_detection",
            "version": "1.0",
            "capabilities": ["sound_events"],
            "isDefault": False,
        },
        {
            "id": "ast",
            "name": "AST",
            "description": "Audio Spectrogram Transformer - AudioSet classification",
            "type": "event_detection",
            "version": "1.0",
            "capabilities": ["sound_events"],
            "isDefault": False,
        },
        {
            "id": "pyannote_v4",
            "name": "PyAnnote v4",
            "description": "Speaker diarization with overlap detection",
            "type": "diarization",
            "version": "4.0",
            "capabilities": ["diarization", "embeddings"],
            "isDefault": True,
        },
    ]
    if type:
        models = [m for m in models if m["type"] == type]
    return models


@router.post("/full", status_code=status.HTTP_202_ACCEPTED)
async def run_full_analysis(
    collection_id: UUID = Query(..., alias="collectionId"),
    min_speakers: int | None = Query(None, alias="minSpeakers"),
    max_speakers: int | None = Query(None, alias="maxSpeakers"),
    language: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    """
    Run full analysis pipeline on all files in a collection.

    This queues:
    - VAD (Voice Activity Detection)
    - Speaker Diarization
    - Event Detection (YAMNet + BEATs)
    - Emotion Detection
    - CLAP Embeddings
    """
    from app.db.models.collection import Collection
    from app.db.models.task import Task
    from workers.cpu_tasks import detect_voice_activity
    from workers.gpu_tasks import (
        detect_emotions,
        detect_events_beats,
        detect_sound_events,
        diarize_audio,
    )

    # Verify collection exists
    collection = db.query(Collection).filter(Collection.id == collection_id).first()
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    if not collection.files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collection has no files to analyze",
        )

    task_ids = []

    # Queue analysis for each file
    for audio_file in collection.files:
        file_id_str = str(audio_file.id)

        # 1. VAD (CPU queue - fastest)
        vad_task = Task(
            file_id=audio_file.id,
            task_type="vad",
            status=TaskStatus.PENDING,
        )
        db.add(vad_task)
        db.flush()

        celery_vad = detect_voice_activity.delay(file_id_str, str(vad_task.id))
        vad_task.celery_task_id = celery_vad.id
        task_ids.append(str(vad_task.id))

        # 2. Event Detection (GPU queue)
        event_task = Task(
            file_id=audio_file.id,
            task_type="event_detection",
            status=TaskStatus.PENDING,
            parameters={"model": "yamnet"},
        )
        db.add(event_task)
        db.flush()

        celery_events = detect_sound_events.delay(file_id_str, str(event_task.id))
        event_task.celery_task_id = celery_events.id
        task_ids.append(str(event_task.id))

        # 2b. BEATs Event Detection (GPU queue)
        beats_event_task = Task(
            file_id=audio_file.id,
            task_type="event_detection",
            status=TaskStatus.PENDING,
            parameters={"model": "beats"},
        )
        db.add(beats_event_task)
        db.flush()

        celery_beats = detect_events_beats.delay(file_id_str, str(beats_event_task.id))
        beats_event_task.celery_task_id = celery_beats.id
        task_ids.append(str(beats_event_task.id))

        # 3. Diarization (GPU queue)
        diarize_task = Task(
            file_id=audio_file.id,
            task_type="diarization",
            status=TaskStatus.PENDING,
            parameters={
                "min_speakers": min_speakers,
                "max_speakers": max_speakers,
                "extract_embeddings": True,
            },
        )
        db.add(diarize_task)
        db.flush()

        celery_diarize = diarize_audio.delay(
            file_id_str,
            str(diarize_task.id),
            min_speakers=min_speakers,
            max_speakers=max_speakers,
            extract_embeddings=True,
        )
        diarize_task.celery_task_id = celery_diarize.id
        task_ids.append(str(diarize_task.id))

        # 4. Emotion Detection (GPU queue)
        emotion_task = Task(
            file_id=audio_file.id,
            task_type="emotion_detection",
            status=TaskStatus.PENDING,
        )
        db.add(emotion_task)
        db.flush()

        celery_emotion = detect_emotions.delay(file_id_str, str(emotion_task.id))
        emotion_task.celery_task_id = celery_emotion.id
        task_ids.append(str(emotion_task.id))

        # 5. CLAP Embeddings (embedding queue - needed for text search)
        clap_task = Task(
            file_id=audio_file.id,
            task_type="clap_embedding",
            status=TaskStatus.PENDING,
            parameters={},
        )
        db.add(clap_task)
        db.flush()

        try:
            from workers.embedding_tasks import extract_clap_embedding
            celery_clap = extract_clap_embedding.delay(file_id_str, str(clap_task.id))
            clap_task.celery_task_id = celery_clap.id
        except Exception as e:
            logger.warning(f"Failed to dispatch CLAP task for file {file_id_str}: {e}")
            clap_task.status = TaskStatus.FAILED
            clap_task.error = f"Task dispatch failed: {e}"
        task_ids.append(str(clap_task.id))

    db.commit()

    return {
        "message": f"Analysis started for {len(collection.files)} files",
        "collection_id": str(collection_id),
        "task_ids": task_ids,
        "file_count": len(collection.files),
    }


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

    Uses YAMNet, BEATs, or AST for 527-class sound event detection and optionally
    CLAP for custom zero-shot classification.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task

    # Verify file exists
    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    # Validate model choice
    valid_models = ["yamnet", "beats", "ast"]
    model = request.model if request.model in valid_models else "yamnet"

    # Create task record
    task = Task(
        file_id=file_id,
        task_type="event_detection",
        status=TaskStatus.PENDING,
        parameters={
            "model": model,
            "confidence_threshold": request.confidence_threshold,
            "use_clap": request.use_clap,
            "custom_categories": request.custom_categories,
            "min_duration": request.min_duration,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Route to appropriate Celery task based on model and CLAP usage
    if model == "beats":
        from workers.gpu_tasks import detect_events_beats

        celery_task = detect_events_beats.delay(
            str(file_id),
            str(task.id),
            confidence_threshold=request.confidence_threshold,
            min_duration=request.min_duration,
        )
    elif model == "ast":
        from workers.gpu_tasks import detect_events_ast

        celery_task = detect_events_ast.delay(
            str(file_id),
            str(task.id),
            confidence_threshold=request.confidence_threshold,
            min_duration=request.min_duration,
        )
    elif request.use_clap and request.custom_categories:
        # Route CLAP zero-shot detection to GPU worker
        from workers.gpu_tasks import detect_events_clap

        celery_task = detect_events_clap.delay(
            str(file_id),
            str(task.id),
            confidence_threshold=request.confidence_threshold,
            custom_categories=request.custom_categories,
            min_duration=request.min_duration,
        )
    else:
        # Route YAMNet to GPU worker
        from workers.gpu_tasks import detect_sound_events as detect_task

        celery_task = detect_task.delay(
            str(file_id),
            str(task.id),
            confidence_threshold=request.confidence_threshold,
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

    # Route to appropriate worker based on model
    if request.model == "sam_audio":
        from workers.sam_tasks import separate_with_sam

        celery_task = separate_with_sam.delay(
            str(file_id),
            str(task.id),
            text_prompt=request.text_prompt or "",
        )
    else:
        from workers.gpu_tasks import separate_sources as separate_task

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
    from workers.enhance_tasks import enhance_audio as enhance_task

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
    model: str | None = None,
    db: Session = Depends(get_db),
) -> dict:
    """
    Get sound event detection results for a file.

    Optionally filter by detection model (yamnet, beats, ast).
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    query = db.query(SoundEvent).filter(SoundEvent.file_id == file_id)
    if model:
        query = query.filter(SoundEvent.model == model)
    events = query.all()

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
                "model": e.model,
            }
            for e in events
        ],
        "total_events": len(events),
    }


@router.post(
    "/detect-emotions/{file_id}",
    response_model=EmotionDetectionResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def detect_emotions(
    file_id: UUID,
    request: EmotionDetectionRequest,
    db: Session = Depends(get_db),
) -> EmotionDetectionResponse:
    """
    Start emotion detection for an audio file.

    Uses Emotion2Vec+ to detect emotions. If use_diarization is True,
    detects emotions per speaker segment.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.gpu_tasks import detect_emotions as detect_emotions_task

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    task = Task(
        file_id=file_id,
        task_type="emotion_detection",
        status=TaskStatus.PENDING,
        parameters={"use_diarization": request.use_diarization},
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    celery_task = detect_emotions_task.delay(
        str(file_id),
        str(task.id),
        use_diarization=request.use_diarization,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return EmotionDetectionResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="Emotion detection task submitted",
    )


@router.get("/emotions/{file_id}/results")
async def get_emotion_detection_results(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """Get emotion detection results for a file."""
    from app.db.models.audio_file import AudioFile
    from app.db.models.emotion_segment import EmotionSegment

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    segments = (
        db.query(EmotionSegment)
        .filter(EmotionSegment.file_id == file_id)
        .order_by(EmotionSegment.start_time)
        .all()
    )

    return {
        "file_id": str(file_id),
        "segments": [
            {
                "id": str(s.id),
                "start": s.start_time,
                "end": s.end_time,
                "emotion": s.emotion,
                "confidence": s.confidence,
                "scores": s.scores,
                "speaker_segment_id": str(s.speaker_segment_id) if s.speaker_segment_id else None,
                "model": s.model,
            }
            for s in segments
        ],
        "total_segments": len(segments),
    }


@router.post(
    "/vad/{file_id}",
    response_model=VadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def detect_voice_activity(
    file_id: UUID,
    request: VadRequest,
    db: Session = Depends(get_db),
) -> VadResponse:
    """
    Start voice activity detection for an audio file.

    Uses Silero VAD v6. CPU-only, runs on the cpu queue.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.cpu_tasks import detect_voice_activity as vad_task

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    task = Task(
        file_id=file_id,
        task_type="vad",
        status=TaskStatus.PENDING,
        parameters={
            "threshold": request.threshold,
            "min_speech_duration_ms": request.min_speech_duration_ms,
            "min_silence_duration_ms": request.min_silence_duration_ms,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    celery_task = vad_task.delay(
        str(file_id),
        str(task.id),
        threshold=request.threshold,
        min_speech_duration_ms=request.min_speech_duration_ms,
        min_silence_duration_ms=request.min_silence_duration_ms,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return VadResponse(
        task_id=task.id,
        file_id=file_id,
        status=TaskStatus.PENDING,
        message="VAD task submitted",
    )


@router.get("/vad/{file_id}/results")
async def get_vad_results(
    file_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """Get VAD results for a file."""
    from app.db.models.audio_file import AudioFile
    from app.db.models.vad_segment import VadSegment

    audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
    if not audio_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"File {file_id} not found",
        )

    segments = (
        db.query(VadSegment)
        .filter(VadSegment.file_id == file_id)
        .order_by(VadSegment.start_time)
        .all()
    )

    return {
        "file_id": str(file_id),
        "segments": [
            {
                "id": str(s.id),
                "start": s.start_time,
                "end": s.end_time,
                "confidence": s.confidence,
                "is_speech": s.is_speech,
                "model": s.model,
            }
            for s in segments
        ],
        "total_segments": len(segments),
        "speech_segments": sum(1 for s in segments if s.is_speech),
        "silence_segments": sum(1 for s in segments if not s.is_speech),
    }


@router.post("/alignment", status_code=status.HTTP_202_ACCEPTED)
async def auto_align_tracks(
    collection_id: UUID = Query(..., description="Collection to align"),
    reference_index: int = Query(0, description="Index of reference track"),
    method: str = Query("correlation", description="Alignment method: correlation, clap, manual"),
    max_lag_seconds: float = Query(10.0, description="Maximum alignment lag in seconds"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Start automatic track alignment for a collection.

    Uses cross-correlation or other methods to align multiple audio tracks.
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.task import Task
    from workers.cpu_tasks import align_audio

    # Verify collection exists and has files
    from app.services.collection_service import CollectionService

    service = CollectionService(db)
    collection = service.get_collection(collection_id)
    if not collection:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Collection {collection_id} not found",
        )

    if not collection.files or len(collection.files) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Collection must have at least 2 files for alignment",
        )

    # Create task record
    task = Task(
        task_type="alignment",
        status=TaskStatus.PENDING,
        parameters={
            "collection_id": str(collection_id),
            "reference_index": reference_index,
            "method": method,
            "max_lag_seconds": max_lag_seconds,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit Celery task
    celery_task = align_audio.delay(
        str(collection_id),
        str(task.id),
        reference_index=reference_index,
        method=method,
        max_lag_seconds=max_lag_seconds,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "collection_id": str(collection_id),
        "status": "submitted",
        "message": "Track alignment task submitted",
    }


@router.post("/search")
async def semantic_search(
    query: str = Query(..., description="Search query text"),
    collection_id: UUID | None = Query(default=None, description="Collection to search"),
    file_id: UUID | None = Query(default=None, description="Single file to search (for file-mode view)"),
    models: list[str] = Query(default=["clap"], description="Models to use: clap, beats, sam_audio"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Perform semantic search across a collection or single file using audio ML models.

    Provide either collection_id or file_id (at least one required).

    - CLAP: text-to-audio similarity search via OpenSearch embeddings
    - BEATs: label-based search in detected events
    - SAM Audio: triggers text-guided source separation
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent
    from app.services.collection_service import CollectionService

    if not collection_id and not file_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Either collection_id or file_id must be provided",
        )

    file_ids: list[str] = []

    if collection_id:
        service = CollectionService(db)
        collection = service.get_collection(collection_id)
        if not collection:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Collection {collection_id} not found",
            )
        file_ids = [str(f.id) for f in collection.files] if collection.files else []
    elif file_id:
        audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
        if not audio_file:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"File {file_id} not found",
            )
        file_ids = [str(file_id)]

    results: dict = {"query": query, "models_used": models, "results": {}}

    # BEATs/YAMNet: search existing event labels
    if "beats" in models or "yamnet" in models:
        events = (
            db.query(SoundEvent)
            .filter(
                SoundEvent.file_id.in_([UUID(fid) for fid in file_ids]),
                SoundEvent.label.ilike(f"%{query}%"),
            )
            .order_by(SoundEvent.confidence.desc())
            .limit(50)
            .all()
        )
        results["results"]["events"] = [
            {
                "id": str(e.id),
                "file_id": str(e.file_id),
                "label": e.label,
                "category": e.category,
                "start": e.start_time,
                "end": e.end_time,
                "confidence": e.confidence,
                "model": e.model,
            }
            for e in events
        ]

    # CLAP: text-to-audio similarity search via OpenSearch embeddings
    if "clap" in models and file_ids:
        try:
            from workers.embedding_tasks import get_clap_text_embedding
            from app.services.opensearch_service import get_opensearch_client

            # Generate text embedding via Celery task (runs on embedding worker)
            text_embedding_result = get_clap_text_embedding.apply_async(
                args=[query], queue="embedding"
            ).get(timeout=30)
            text_embedding = text_embedding_result

            client = get_opensearch_client()
            if client and text_embedding is not None:
                knn_query: dict = {
                    "size": 50,
                    "query": {
                        "knn": {
                            "embedding": {
                                "vector": text_embedding,  # Already a list from task
                                "k": 50,
                                "filter": {
                                    "terms": {"file_id": file_ids},
                                },
                            }
                        }
                    },
                }

                response = client.search(
                    index=settings.OPENSEARCH_AUDIO_INDEX,
                    body=knn_query,
                )

                audio_matches = []
                for hit in response.get("hits", {}).get("hits", []):
                    source = hit["_source"]
                    audio_matches.append({
                        "file_id": source.get("file_id"),
                        "chunk_index": source.get("chunk_index"),
                        "start": source.get("start_time"),
                        "end": source.get("end_time"),
                        "similarity": hit.get("_score", 0),
                    })

                results["results"]["audio_matches"] = audio_matches
            else:
                results["results"]["audio_matches"] = []
        except Exception as e:
            logger.warning(f"CLAP search failed: {e}")
            results["results"]["audio_matches"] = []

    # SAM Audio: dispatch separation task to SAM worker
    if "sam_audio" in models and file_ids:
        from app.db.models.task import Task
        from workers.sam_tasks import separate_with_sam

        # Create separation task for first file (user can target specific file later)
        task = Task(
            file_id=UUID(file_ids[0]),
            task_type="separation",
            status=TaskStatus.PENDING,
            parameters={
                "model": "sam_audio",
                "text_prompt": query,
            },
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        celery_task = separate_with_sam.delay(
            file_ids[0],
            str(task.id),
            text_prompt=query,
        )
        task.celery_task_id = celery_task.id
        db.commit()

        results["results"]["separation"] = {
            "task_id": str(task.id),
            "status": "submitted",
            "message": f"SAM Audio separation queued for query: {query}",
        }

    return results
