"""
GPU Tasks

Celery tasks that require GPU acceleration.
"""

import logging
import os

from celery import shared_task

from app.core.config import settings
from app.core.constants import TaskStatus
from workers.utils import update_task_status

logger = logging.getLogger(__name__)


@shared_task(bind=True, queue="gpu")
def detect_sound_events(
    self,
    file_id: str,
    task_id: str,
    confidence_threshold: float = 0.3,
    min_duration: float = 0.1,
) -> dict:
    """
    Run sound event detection on an audio file using YAMNet (PyTorch).

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        confidence_threshold: Detection threshold
        min_duration: Minimum event duration

    Returns:
        Event detection results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    temp_path = os.path.join(settings.UPLOAD_DIR, f"events_{file_id}.tmp")
    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Run YAMNet (PyTorch) via model registry for VRAM management
            yamnet = model_registry.get("yamnet")
            events = yamnet.detect_events(
                audio,
                sample_rate=sr,
                confidence_threshold=confidence_threshold,
                min_duration=min_duration,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=60)

            # Delete existing events from this model for this file (prevents duplicates on re-run)
            db.query(SoundEvent).filter(
                SoundEvent.file_id == file_id,
                SoundEvent.model == "yamnet",
            ).delete()

            # Store events
            for event in events:
                db_event = SoundEvent(
                    file_id=file_id,
                    label=event["label"],
                    category=event.get("category"),
                    start_time=event["start"],
                    end_time=event["end"],
                    confidence=event.get("confidence"),
                    model="yamnet",
                )
                db.add(db_event)

            db.commit()

            result = {
                "file_id": str(file_id),
                "model": "yamnet",
                "event_count": len(events),
                "categories": list({e.get("category", "Unknown") for e in events}),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Event detection failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@shared_task(bind=True, queue="gpu")
def diarize_audio(
    self,
    file_id: str,
    task_id: str,
    min_speakers: int | None = None,
    max_speakers: int | None = None,
    num_speakers: int | None = None,
    extract_embeddings: bool = True,
) -> dict:
    """
    Run speaker diarization on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        min_speakers: Minimum speakers
        max_speakers: Maximum speakers
        num_speakers: Exact number of speakers
        extract_embeddings: Whether to extract speaker embeddings

    Returns:
        Diarization results
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.speaker import Speaker
    from app.db.models.speaker_segment import SpeakerSegment
    from app.db.session import SessionManager
    from app.ml.pyannote_v4 import extract_embeddings_from_pipeline, run_diarization
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"diarize_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            # Run diarization
            logger.info(f"Running diarization on {file_id}")
            results = run_diarization(
                temp_path,
                min_speakers=min_speakers,
                max_speakers=max_speakers,
                num_speakers=num_speakers,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=60)

            # Create speakers and segments
            speaker_map: dict[str, Speaker] = {}

            for speaker_name in results["speakers"]:
                speaker = Speaker(
                    name=speaker_name,
                    file_id=file_id,
                    collection_id=audio_file.collection_id,
                )
                db.add(speaker)
                db.flush()
                speaker_map[speaker_name] = speaker

            # Create segments
            for seg in results["segments"]:
                seg_speaker: Speaker | None = speaker_map.get(seg["speaker"])
                if seg_speaker:
                    segment = SpeakerSegment(
                        file_id=file_id,
                        speaker_id=seg_speaker.id,
                        start_time=seg["start"],
                        end_time=seg["end"],
                        confidence=seg.get("confidence"),
                    )
                    db.add(segment)

            # Update speaker stats
            for speaker in speaker_map.values():
                speaker.segment_count = len(
                    [s for s in results["segments"] if s["speaker"] == speaker.name]
                )
                speaker.total_speaking_time = sum(
                    s["end"] - s["start"]
                    for s in results["segments"]
                    if s["speaker"] == speaker.name
                )

            db.commit()

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Extract embeddings using pipeline's own model (non-blocking)
            pipeline = results.get("pipeline")
            if extract_embeddings and pipeline is not None:
                try:
                    logger.info("Extracting speaker embeddings from pipeline")
                    embeddings = extract_embeddings_from_pipeline(
                        pipeline,
                        temp_path,
                        results["segments"],
                    )

                    for speaker_name, embedding in embeddings.items():
                        emb_speaker: Speaker | None = speaker_map.get(speaker_name)
                        if emb_speaker:
                            emb_speaker.embedding = embedding.tolist()
                            emb_speaker.embedding_model = "pyannote"

                    db.commit()
                except Exception as emb_err:
                    logger.warning(f"Embedding extraction failed (non-blocking): {emb_err}")

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "file_id": str(file_id),
                "speaker_count": len(results["speakers"]),
                "segment_count": len(results["segments"]),
                "overlap_count": len(results.get("overlaps", [])),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Diarization failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="gpu")
def detect_events_beats(
    self,
    file_id: str,
    task_id: str,
    confidence_threshold: float = 0.5,
    min_duration: float = 0.1,
) -> dict | None:
    """
    Run BEATs sound event detection on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        confidence_threshold: Minimum confidence for detection
        min_duration: Minimum event duration in seconds

    Returns:
        Detection results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    temp_path = os.path.join(settings.UPLOAD_DIR, f"beats_{file_id}.tmp")
    try:
        with SessionManager() as db:
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            audio, sr = sf.read(temp_path)
            try:
                beats = model_registry.get("beats")
            except Exception as e:
                update_task_status(task_id, TaskStatus.FAILED, error=f"Failed to load model: {e!s}")
                return None
            events = beats.detect_events(
                audio,
                sr,
                confidence_threshold=confidence_threshold,
                min_duration=min_duration,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Delete existing events from this model for this file (prevents duplicates on re-run)
            db.query(SoundEvent).filter(
                SoundEvent.file_id == file_id,
                SoundEvent.model == "beats",
            ).delete()

            for event in events:
                db.add(
                    SoundEvent(
                        file_id=file_id,
                        label=event["label"],
                        category=event.get("category"),
                        start_time=event["start"],
                        end_time=event["end"],
                        confidence=event.get("confidence"),
                        model="beats",
                    )
                )
            db.commit()

            result = {
                "file_id": str(file_id),
                "model": "beats",
                "event_count": len(events),
                "categories": list({e.get("category", "Unknown") for e in events}),
            }
            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"BEATs event detection failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@shared_task(bind=True, queue="gpu")
def detect_events_ast(
    self,
    file_id: str,
    task_id: str,
    confidence_threshold: float = 0.3,
    min_duration: float = 0.1,
) -> dict | None:
    """
    Run AST sound event detection on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        confidence_threshold: Minimum confidence for detection
        min_duration: Minimum event duration in seconds

    Returns:
        Detection results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.models.sound_event import SoundEvent
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    temp_path = os.path.join(settings.UPLOAD_DIR, f"ast_{file_id}.tmp")
    try:
        with SessionManager() as db:
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            audio, sr = sf.read(temp_path)
            try:
                ast_model = model_registry.get("ast")
            except Exception as e:
                update_task_status(task_id, TaskStatus.FAILED, error=f"Failed to load model: {e!s}")
                return None
            events = ast_model.detect_events(
                audio,
                sr,
                confidence_threshold=confidence_threshold,
                min_duration=min_duration,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Delete existing events from this model for this file (prevents duplicates on re-run)
            db.query(SoundEvent).filter(
                SoundEvent.file_id == file_id,
                SoundEvent.model == "ast",
            ).delete()

            for event in events:
                db.add(
                    SoundEvent(
                        file_id=file_id,
                        label=event["label"],
                        category=event.get("category"),
                        start_time=event["start"],
                        end_time=event["end"],
                        confidence=event.get("confidence"),
                        model="ast",
                    )
                )
            db.commit()

            result = {
                "file_id": str(file_id),
                "model": "ast",
                "event_count": len(events),
                "categories": list({e.get("category", "Unknown") for e in events}),
            }
            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"AST event detection failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@shared_task(bind=True, queue="gpu")
def detect_emotions(
    self,
    file_id: str,
    task_id: str,
    use_diarization: bool = True,
) -> dict | None:
    """
    Run emotion detection on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        use_diarization: If True, detect per speaker segment

    Returns:
        Emotion detection results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.models.emotion_segment import EmotionSegment
    from app.db.models.speaker_segment import SpeakerSegment
    from app.db.models.vad_segment import VadSegment
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Check if voice/speech was detected via VAD before processing
            vad_segments = (
                db.query(VadSegment)
                .filter(VadSegment.file_id == file_id, VadSegment.is_speech.is_(True))
                .all()
            )

            # Also check for speaker segments as alternative voice indicator
            speaker_segments = (
                db.query(SpeakerSegment)
                .filter(SpeakerSegment.file_id == file_id)
                .order_by(SpeakerSegment.start_time)
                .all()
            )

            if not vad_segments and not speaker_segments:
                logger.info(f"No voice/speech detected in {file_id}, skipping emotion detection")
                result_data = {
                    "file_id": str(file_id),
                    "model": "emotion2vec_plus",
                    "segment_count": 0,
                    "skipped": True,
                    "reason": "No voice activity detected",
                }
                update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result_data)
                return result_data

            temp_path = os.path.join(settings.UPLOAD_DIR, f"emotion_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            audio, sr = sf.read(temp_path)
            try:
                emotion_model = model_registry.get("emotion2vec")
            except Exception as e:
                update_task_status(task_id, TaskStatus.FAILED, error=f"Failed to load model: {e!s}")
                return None

            if use_diarization and speaker_segments:
                # Use speaker segments for emotion detection
                seg_dicts = [
                    {"start": s.start_time, "end": s.end_time, "id": str(s.id)}
                    for s in speaker_segments
                ]
                results = emotion_model.predict_segments(audio, seg_dicts, sr)

                update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

                for i, result in enumerate(results):
                    db.add(
                        EmotionSegment(
                            file_id=file_id,
                            speaker_segment_id=speaker_segments[i].id
                            if i < len(speaker_segments)
                            else None,
                            start_time=result["start"],
                            end_time=result["end"],
                            emotion=result["emotion"],
                            confidence=result["confidence"],
                            scores=result["scores"],
                            model="emotion2vec_plus",
                        )
                    )
            elif vad_segments:
                # Use VAD speech segments for emotion detection
                seg_dicts = [{"start": s.start_time, "end": s.end_time} for s in vad_segments]
                results = emotion_model.predict_segments(audio, seg_dicts, sr)
                update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

                for result in results:
                    db.add(
                        EmotionSegment(
                            file_id=file_id,
                            start_time=result["start"],
                            end_time=result["end"],
                            emotion=result["emotion"],
                            confidence=result["confidence"],
                            scores=result["scores"],
                            model="emotion2vec_plus",
                        )
                    )
            else:
                # Fallback: chunk into 3s windows (only reached if we have speakers but no VAD)
                chunk_duration = 3.0
                duration = len(audio) / sr
                seg_dicts = []
                t = 0.0
                while t < duration:
                    end_t = min(t + chunk_duration, duration)
                    seg_dicts.append({"start": t, "end": end_t})
                    t = end_t

                results = emotion_model.predict_segments(audio, seg_dicts, sr)
                update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

                for result in results:
                    db.add(
                        EmotionSegment(
                            file_id=file_id,
                            start_time=result["start"],
                            end_time=result["end"],
                            emotion=result["emotion"],
                            confidence=result["confidence"],
                            scores=result["scores"],
                            model="emotion2vec_plus",
                        )
                    )

            db.commit()

            if os.path.exists(temp_path):
                os.remove(temp_path)

            result_data = {
                "file_id": str(file_id),
                "model": "emotion2vec_plus",
                "segment_count": len(results) if "results" in dir() else 0,
            }
            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result_data)
            return result_data

    except Exception as e:
        logger.error(f"Emotion detection failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="gpu")
def extract_speaker_embedding(
    self,
    speaker_id: str,
    task_id: str,
) -> dict:
    """
    Extract or update speaker embedding.

    Args:
        speaker_id: Speaker UUID
        task_id: Task UUID

    Returns:
        Embedding extraction results
    """
    from app.db.models.audio_file import AudioFile
    from app.db.models.speaker import Speaker
    from app.db.models.speaker_segment import SpeakerSegment
    from app.db.session import SessionManager
    from app.ml.pyannote_v4 import extract_embeddings_from_pipeline
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get speaker
            speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
            if not speaker:
                raise ValueError(f"Speaker {speaker_id} not found")

            # Get segments
            segments = (
                db.query(SpeakerSegment).filter(SpeakerSegment.speaker_id == speaker_id).all()
            )

            if not segments:
                raise ValueError(f"No segments found for speaker {speaker_id}")

            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == speaker.file_id).first()

            if not audio_file:
                raise ValueError(f"Audio file not found for speaker {speaker_id}")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"embed_{speaker_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=30)

            # Use the pyannote pipeline's own embedding model

            pipeline = model_registry.get("pyannote")
            seg_dicts = [
                {"speaker": speaker.name, "start": s.start_time, "end": s.end_time}
                for s in segments
            ]

            embeddings_map = extract_embeddings_from_pipeline(
                pipeline,
                temp_path,
                seg_dicts,
            )

            if not embeddings_map or speaker.name not in embeddings_map:
                raise ValueError("Could not extract any valid embeddings")

            final_embedding = embeddings_map[speaker.name]

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Update speaker
            speaker.embedding = final_embedding.tolist()
            speaker.embedding_model = "pyannote"
            db.commit()

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "speaker_id": str(speaker_id),
                "segment_count": len(segments),
                "embedding_dimension": len(final_embedding),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Embedding extraction failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
