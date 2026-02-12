"""
CPU Tasks

Celery tasks that run on CPU.
"""

import logging
import os

from celery import shared_task

from app.core.config import settings
from app.core.constants import TaskStatus
from workers.utils import update_task_status

logger = logging.getLogger(__name__)


@shared_task(bind=True, queue="cpu")
def detect_voice_activity(
    self,
    file_id: str,
    task_id: str,
    threshold: float = 0.5,
    min_speech_duration_ms: int = 250,
    min_silence_duration_ms: int = 100,
) -> dict:
    """
    Run voice activity detection on an audio file using Silero VAD.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        threshold: Speech detection threshold
        min_speech_duration_ms: Minimum speech duration in ms
        min_silence_duration_ms: Minimum silence between speech in ms

    Returns:
        VAD results
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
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

            temp_path = os.path.join(settings.UPLOAD_DIR, f"vad_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            audio, sr = sf.read(temp_path)
            try:
                vad = model_registry.get("silero_vad")
            except Exception as e:
                update_task_status(task_id, TaskStatus.FAILED,
                    error=f"Failed to load model: {str(e)}")
                return
            segments = vad.detect_speech(
                audio,
                sr,
                threshold=threshold,
                min_speech_duration_ms=min_speech_duration_ms,
                min_silence_duration_ms=min_silence_duration_ms,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            for seg in segments:
                db.add(
                    VadSegment(
                        file_id=file_id,
                        start_time=seg["start"],
                        end_time=seg["end"],
                        confidence=seg["confidence"],
                        is_speech=seg["is_speech"],
                        model="silero_vad",
                    )
                )
            db.commit()

            if os.path.exists(temp_path):
                os.remove(temp_path)

            speech_count = sum(1 for s in segments if s["is_speech"])
            result = {
                "file_id": str(file_id),
                "model": "silero_vad",
                "total_segments": len(segments),
                "speech_segments": speech_count,
                "silence_segments": len(segments) - speech_count,
            }
            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"VAD failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="cpu")
def align_audio(
    self,
    file_ids: list[str],
    task_id: str,
    reference_index: int = 0,
    max_lag_seconds: float = 10.0,
) -> dict:
    """
    Align multiple audio files to a reference.

    Args:
        file_ids: List of audio file UUIDs
        task_id: Task UUID
        reference_index: Index of reference file
        max_lag_seconds: Maximum lag to search

    Returns:
        Alignment results with offsets
    """
    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.services.alignment_service import align_audio_files
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Download all files
            file_paths = []
            temp_dir = os.path.join(settings.UPLOAD_DIR, f"align_{task_id}")
            os.makedirs(temp_dir, exist_ok=True)

            for i, file_id in enumerate(file_ids):
                audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
                if not audio_file:
                    raise ValueError(f"Audio file {file_id} not found")

                temp_path = os.path.join(temp_dir, f"file_{i}.wav")
                minio_service.download_file(
                    settings.MINIO_BUCKET_AUDIO,
                    os.path.basename(audio_file.storage_path),
                    temp_path,
                )
                file_paths.append(temp_path)

                update_task_status(
                    task_id, TaskStatus.PROCESSING, progress=10 + (i / len(file_ids)) * 30
                )

            # Run alignment
            results = align_audio_files(
                file_paths,
                reference_index=reference_index,
                max_lag_seconds=max_lag_seconds,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Cleanup
            for path in file_paths:
                if os.path.exists(path):
                    os.remove(path)
            if os.path.exists(temp_dir):
                os.rmdir(temp_dir)

            result = {
                "file_ids": file_ids,
                "offsets": results["offsets"],
                "reference_index": reference_index,
                "common_region": results["common_region"],
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Alignment failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="cpu")
def extract_audio_features(
    self,
    file_id: str,
    task_id: str,
    features: list[str] | None = None,
    frame_size: int = 2048,
    hop_size: int = 1024,
) -> dict:
    """
    Extract audio features using Essentia.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        features: Features to extract
        frame_size: Analysis frame size
        hop_size: Analysis hop size

    Returns:
        Extracted features
    """
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.models.audio_metrics import AudioMetrics
    from app.db.session import SessionManager
    from app.ml.models.essentia_wrapper import essentia_wrapper
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"features_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=20)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Extract features
            extracted = essentia_wrapper.extract_features(
                audio,
                sample_rate=sr,
                features=features,
                frame_size=frame_size,
                hop_size=hop_size,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=60)

            # Extract key and loudness
            key_info = essentia_wrapper.extract_key(audio, sr)
            loudness_info = essentia_wrapper.extract_loudness(audio, sr)

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Store in database
            metrics = db.query(AudioMetrics).filter(AudioMetrics.file_id == file_id).first()

            if not metrics:
                metrics = AudioMetrics(file_id=file_id)
                db.add(metrics)

            # Update metrics
            metrics.rms = extracted.get("rms")
            metrics.peak = extracted.get("peak")
            metrics.spectral_centroid = extracted.get("spectral_centroid")
            metrics.spectral_bandwidth = extracted.get("spectral_bandwidth")
            metrics.spectral_rolloff = extracted.get("spectral_rolloff")
            metrics.zero_crossing_rate = extracted.get("zero_crossing_rate")
            metrics.tempo = extracted.get("tempo")
            metrics.beat_count = extracted.get("beat_count")
            metrics.mfcc_mean = extracted.get("mfcc")
            metrics.chroma_mean = extracted.get("chroma")
            metrics.key = key_info
            metrics.lufs = loudness_info.get("lufs_approx")
            metrics.dynamic_range = extracted.get("dynamic_range")
            metrics.features = extracted

            db.commit()

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "file_id": str(file_id),
                "features": list(extracted.keys()),
                "tempo": extracted.get("tempo"),
                "key": key_info.get("key"),
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Feature extraction failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="cpu")
def cluster_speakers(
    self,
    task_id: str,
    collection_id: str | None = None,
    file_ids: list[str] | None = None,
    threshold: float = 0.7,
    method: str = "agglomerative",
) -> dict:
    """
    Cluster speakers across files.

    Args:
        task_id: Task UUID
        collection_id: Collection to cluster (or file_ids)
        file_ids: Specific files to cluster
        threshold: Clustering threshold
        method: Clustering method

    Returns:
        Clustering results
    """
    import numpy as np

    from app.db.models.speaker import Speaker
    from app.db.session import SessionManager
    from app.services.opensearch_service import get_speaker_embedding
    from app.services.speaker_clustering import SpeakerClusteringService

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get speakers
            if collection_id:
                speakers = db.query(Speaker).filter(Speaker.collection_id == collection_id).all()
            elif file_ids:
                speakers = db.query(Speaker).filter(Speaker.file_id.in_(file_ids)).all()
            else:
                raise ValueError("Must provide collection_id or file_ids")

            if not speakers:
                result = {"clusters": {}, "speaker_count": 0}
                update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
                return result

            update_task_status(task_id, TaskStatus.PROCESSING, progress=20)

            # Collect embeddings
            embeddings = []
            speaker_ids = []

            for speaker in speakers:
                embedding = get_speaker_embedding(str(speaker.id))
                if embedding is not None:
                    embeddings.append(embedding)
                    speaker_ids.append(str(speaker.id))

            if not embeddings:
                result = {
                    "clusters": {},
                    "speaker_count": len(speakers),
                    "with_embeddings": 0,
                }
                update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
                return result

            update_task_status(task_id, TaskStatus.PROCESSING, progress=50)

            # Cluster
            service = SpeakerClusteringService(threshold=threshold)
            clusters = service.cluster_embeddings(
                np.array(embeddings),
                speaker_ids,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Update speaker metadata with cluster info
            for cluster_id, cluster_speaker_ids in clusters.items():
                for speaker_id in cluster_speaker_ids:
                    speaker = db.query(Speaker).filter(Speaker.id == speaker_id).first()
                    if speaker:
                        if speaker.speaker_metadata is None:
                            speaker.speaker_metadata = {}
                        speaker.speaker_metadata["cluster_id"] = cluster_id
                        speaker.speaker_metadata["cluster_size"] = len(cluster_speaker_ids)

            db.commit()

            result = {
                "clusters": clusters,
                "cluster_count": len(clusters),
                "speaker_count": len(speakers),
                "with_embeddings": len(embeddings),
                "threshold": threshold,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Clustering failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="cpu")
def analyze_audio_metrics(
    self,
    file_id: str,
    task_id: str,
) -> dict:
    """
    Analyze audio metrics and quality.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID

    Returns:
        Analysis results
    """
    import numpy as np
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"analyze_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=20)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Basic metrics
            audio_mono = np.mean(audio, axis=1) if len(audio.shape) > 1 else audio

            # RMS and peak
            rms = float(np.sqrt(np.mean(audio_mono**2)))
            peak = float(np.max(np.abs(audio_mono)))

            # Dynamic range (simplified)
            sorted_rms = np.sort(np.abs(audio_mono))
            loud_portion = sorted_rms[int(len(sorted_rms) * 0.9) :]
            quiet_portion = sorted_rms[: int(len(sorted_rms) * 0.1)]
            quiet_mean = np.mean(quiet_portion) if len(quiet_portion) > 0 else 0
            dynamic_range = float(20 * np.log10(np.mean(loud_portion) / (quiet_mean + 1e-10)))

            # Clipping detection
            clipping_threshold = 0.99
            clipping_samples = np.sum(np.abs(audio_mono) >= clipping_threshold)
            clipping_percentage = float(clipping_samples / len(audio_mono) * 100)

            # DC offset
            dc_offset = float(np.mean(audio_mono))

            update_task_status(task_id, TaskStatus.PROCESSING, progress=80)

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "file_id": str(file_id),
                "rms": rms,
                "rms_db": float(20 * np.log10(rms + 1e-10)),
                "peak": peak,
                "peak_db": float(20 * np.log10(peak + 1e-10)),
                "dynamic_range_db": dynamic_range,
                "clipping_percentage": clipping_percentage,
                "dc_offset": dc_offset,
                "sample_rate": sr,
                "duration": len(audio_mono) / sr,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Analysis failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
