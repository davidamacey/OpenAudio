"""
GPU Tasks

Celery tasks that require GPU acceleration.
"""

import logging
import os
from datetime import datetime

from celery import shared_task

from app.core.config import settings
from app.core.constants import TaskStatus

logger = logging.getLogger(__name__)


def update_task_status(
    task_id: str,
    status: str,
    progress: float = 0,
    result: dict | None = None,
    error: str | None = None,
):
    """Update task status in database."""
    from app.db.models.task import Task
    from app.db.session import SessionManager

    with SessionManager() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        if task:
            task.status = status
            task.progress = progress
            if result:
                task.result = result
            if error:
                task.error = error
            if status == TaskStatus.PROCESSING and not task.started_at:
                task.started_at = datetime.utcnow()
            if status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                task.completed_at = datetime.utcnow()
            db.commit()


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
    from app.ml.pyannote_v4 import extract_all_speaker_embeddings, run_diarization
    from app.services.minio_service import minio_service
    from app.services.opensearch_service import add_speaker_embedding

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

            # Extract embeddings
            if extract_embeddings:
                logger.info("Extracting speaker embeddings")
                embeddings = extract_all_speaker_embeddings(
                    temp_path,
                    results["segments"],
                )

                for speaker_name, embedding in embeddings.items():
                    emb_speaker: Speaker | None = speaker_map.get(speaker_name)
                    if emb_speaker:
                        emb_speaker.embedding = embedding.tolist()
                        emb_speaker.embedding_model = "wespeaker"

                        # Index in OpenSearch
                        add_speaker_embedding(
                            speaker_id=str(emb_speaker.id),
                            file_id=str(file_id),
                            name=emb_speaker.name,
                            embedding=embedding.tolist(),
                            collection_id=str(audio_file.collection_id)
                            if audio_file.collection_id
                            else None,
                            segment_count=emb_speaker.segment_count,
                            total_duration=emb_speaker.total_speaking_time,
                        )

                db.commit()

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
def detect_sound_events(
    self,
    file_id: str,
    task_id: str,
    confidence_threshold: float = 0.3,
    use_clap: bool = False,
    custom_categories: list[str] | None = None,
    min_duration: float = 0.1,
) -> dict:
    """
    Run sound event detection on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        confidence_threshold: Detection threshold
        use_clap: Use CLAP for custom categories
        custom_categories: Custom category list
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

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"events_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Run YAMNet
            yamnet = model_registry.get("yamnet")
            events = yamnet.detect_events(
                audio,
                sample_rate=sr,
                confidence_threshold=confidence_threshold,
                min_duration=min_duration,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=60)

            # Run CLAP for custom categories if requested
            if use_clap and custom_categories:
                clap = model_registry.get("clap")
                clap_events = clap.detect_custom_events(
                    audio,
                    custom_categories,
                    sample_rate=sr,
                    threshold=settings.CLAP_SIMILARITY_THRESHOLD,
                )
                events.extend(clap_events)

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Store events
            for event in events:
                db_event = SoundEvent(
                    file_id=file_id,
                    label=event["label"],
                    category=event.get("category"),
                    start_time=event["start"],
                    end_time=event["end"],
                    confidence=event.get("confidence"),
                )
                db.add(db_event)

            db.commit()

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "file_id": str(file_id),
                "event_count": len(events),
                "categories": list({e.get("category", "Unknown") for e in events}),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Event detection failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="gpu")
def separate_sources(
    self,
    file_id: str,
    task_id: str,
    model: str = "demucs",
    stems: list[str] | None = None,
    text_prompt: str | None = None,
) -> dict:
    """
    Run source separation on an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        model: Model to use (demucs or sam_audio)
        stems: Stems to extract (for demucs)
        text_prompt: Text prompt (for sam_audio)

    Returns:
        Separation results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"separate_{file_id}.tmp")
            output_dir = os.path.join(settings.OUTPUT_DIR, str(task_id))
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(output_dir, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            output_paths = {}

            if model == "demucs":
                # Use Demucs
                demucs = model_registry.get("demucs")
                output_paths = demucs.separate_file(temp_path, output_dir, stems)

            elif model == "sam_audio" and text_prompt:
                # Use SAM Audio
                from app.ml.models.sam_audio import SAMAudioWrapper

                audio, sr = sf.read(temp_path)
                sam = SAMAudioWrapper()
                sam.load()

                extracted, residual = sam.separate(audio, text_prompt, sr)

                # Save outputs
                extracted_path = os.path.join(output_dir, "extracted.wav")
                residual_path = os.path.join(output_dir, "residual.wav")
                sf.write(extracted_path, extracted, sr)
                sf.write(residual_path, residual, sr)

                output_paths = {"extracted": extracted_path, "residual": residual_path}
                sam.unload()

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Upload outputs to MinIO
            uploaded_paths = {}
            for stem_name, path in output_paths.items():
                minio_path = f"{task_id}/{stem_name}.wav"
                minio_service.upload_file(
                    path,
                    settings.MINIO_BUCKET_EXPORTS,
                    minio_path,
                )
                uploaded_paths[stem_name] = minio_path

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)
            for path in output_paths.values():
                if os.path.exists(path):
                    os.remove(path)

            result = {
                "file_id": str(file_id),
                "model": model,
                "stems": list(uploaded_paths.keys()),
                "output_paths": uploaded_paths,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Separation failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="gpu")
def enhance_audio(
    self,
    file_id: str,
    task_id: str,
    noise_reduction: float = 1.0,
    atten_limit: float = 100.0,
) -> dict:
    """
    Enhance audio using DeepFilterNet.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        noise_reduction: Noise reduction strength
        atten_limit: Attenuation limit in dB

    Returns:
        Enhancement results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"enhance_{file_id}.tmp")
            output_path = os.path.join(settings.OUTPUT_DIR, f"{task_id}_enhanced.wav")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            os.makedirs(settings.OUTPUT_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Enhance
            deepfilter = model_registry.get("deepfilter")
            enhanced = deepfilter.enhance(
                audio,
                sample_rate=sr,
                atten_limit=atten_limit * noise_reduction,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Save enhanced audio
            sf.write(output_path, enhanced, sr)

            # Upload to MinIO
            minio_path = f"{task_id}/enhanced.wav"
            minio_service.upload_file(
                output_path,
                settings.MINIO_BUCKET_EXPORTS,
                minio_path,
            )

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)
            if os.path.exists(output_path):
                os.remove(output_path)

            result = {
                "file_id": str(file_id),
                "output_path": minio_path,
                "filename": "enhanced.wav",
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Enhancement failed: {e}")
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
    from app.ml.pyannote_v4 import extract_speaker_embedding as extract_embedding
    from app.services.minio_service import minio_service
    from app.services.opensearch_service import add_speaker_embedding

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

            # Extract embeddings from segments and aggregate
            import numpy as np

            embeddings = []
            weights = []

            for seg in segments:
                duration = seg.end_time - seg.start_time
                if duration < 0.5:
                    continue

                embedding = extract_embedding(
                    temp_path,
                    seg.start_time,
                    seg.end_time,
                )

                if embedding is not None:
                    embeddings.append(embedding)
                    weights.append(duration)

            if not embeddings:
                raise ValueError("Could not extract any valid embeddings")

            # Weighted average
            embeddings_array = np.array(embeddings)
            weights_array = np.array(weights) / sum(weights)
            final_embedding = np.average(embeddings_array, axis=0, weights=weights_array)

            # Normalize
            norm = np.linalg.norm(final_embedding)
            if norm > 0:
                final_embedding = final_embedding / norm

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Update speaker
            speaker.embedding = final_embedding.tolist()
            speaker.embedding_model = "wespeaker"
            db.commit()

            # Index in OpenSearch
            add_speaker_embedding(
                speaker_id=str(speaker.id),
                file_id=str(speaker.file_id),
                name=speaker.name,
                embedding=final_embedding.tolist(),
                collection_id=str(speaker.collection_id) if speaker.collection_id else None,
                segment_count=len(segments),
                total_duration=speaker.total_speaking_time,
            )

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "speaker_id": str(speaker_id),
                "segment_count": len(embeddings),
                "embedding_dimension": len(final_embedding),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Embedding extraction failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
