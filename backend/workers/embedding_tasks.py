"""
Embedding Tasks

Celery tasks for embedding extraction and similarity computation.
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


@shared_task(bind=True, queue="embedding")
def extract_clap_embedding(
    self,
    file_id: str,
    task_id: str,
    chunk_duration: float = 10.0,
) -> dict:
    """
    Extract CLAP embeddings for an audio file.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        chunk_duration: Duration of chunks in seconds

    Returns:
        Embedding extraction results
    """
    import numpy as np
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service
    from app.services.opensearch_service import get_opensearch_client

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio file
            audio_file = db.query(AudioFile).filter(AudioFile.id == file_id).first()
            if not audio_file:
                raise ValueError(f"Audio file {file_id} not found")

            # Download file
            temp_path = os.path.join(settings.UPLOAD_DIR, f"clap_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=10)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Convert to mono
            if len(audio.shape) > 1:
                audio = np.mean(audio, axis=1)

            # Get CLAP model
            clap = model_registry.get("clap")

            # Extract embeddings in chunks
            chunk_samples = int(chunk_duration * sr)
            embeddings: list[list[float]] = []
            timestamps: list[dict[str, float | int]] = []

            total_chunks = (len(audio) + chunk_samples - 1) // chunk_samples

            for chunk_idx, start in enumerate(range(0, len(audio), chunk_samples)):
                end = min(start + chunk_samples, len(audio))
                chunk = audio[start:end]

                # Skip very short chunks
                if len(chunk) < sr:  # Less than 1 second
                    continue

                embedding = clap.get_audio_embedding(chunk, sr)
                embeddings.append(embedding.tolist())
                timestamps.append(
                    {
                        "start": start / sr,
                        "end": end / sr,
                        "chunk_index": len(timestamps),
                    }
                )

                progress = 10 + (chunk_idx / total_chunks) * 80
                update_task_status(task_id, TaskStatus.PROCESSING, progress=progress)

            # Store embeddings in OpenSearch
            client = get_opensearch_client()
            if client:
                for _i, (embedding, ts) in enumerate(zip(embeddings, timestamps, strict=False)):
                    doc = {
                        "file_id": str(file_id),
                        "collection_id": str(audio_file.collection_id)
                        if audio_file.collection_id
                        else None,
                        "chunk_index": ts["chunk_index"],
                        "start_time": ts["start"],
                        "end_time": ts["end"],
                        "embedding": embedding,
                        "created_at": datetime.utcnow().isoformat(),
                    }
                    client.index(
                        index=settings.OPENSEARCH_AUDIO_INDEX,
                        body=doc,
                        id=f"{file_id}_{ts['chunk_index']}",
                    )

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "file_id": str(file_id),
                "embedding_count": len(embeddings),
                "chunk_duration": chunk_duration,
                "total_duration": len(audio) / sr,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"CLAP embedding extraction failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="embedding")
def extract_audio_embedding(
    self,
    file_id: str,
    task_id: str,
    start_time: float | None = None,
    end_time: float | None = None,
) -> dict:
    """
    Extract audio embedding for a specific region.

    Args:
        file_id: Audio file UUID
        task_id: Task UUID
        start_time: Region start (optional)
        end_time: Region end (optional)

    Returns:
        Embedding result
    """
    import numpy as np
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
            temp_path = os.path.join(settings.UPLOAD_DIR, f"embed_{file_id}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(audio_file.storage_path),
                temp_path,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=30)

            # Load audio
            audio, sr = sf.read(temp_path)

            # Convert to mono
            if len(audio.shape) > 1:
                audio = np.mean(audio, axis=1)

            # Extract region
            if start_time is not None and end_time is not None:
                start_sample = int(start_time * sr)
                end_sample = int(end_time * sr)
                audio = audio[start_sample:end_sample]

            update_task_status(task_id, TaskStatus.PROCESSING, progress=50)

            # Get CLAP model and extract embedding
            clap = model_registry.get("clap")
            embedding = clap.get_audio_embedding(audio, sr)

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

            result = {
                "file_id": str(file_id),
                "embedding": embedding.tolist(),
                "embedding_dimension": len(embedding),
                "start_time": start_time,
                "end_time": end_time,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Audio embedding extraction failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(bind=True, queue="embedding")
def compute_similarity(
    self,
    task_id: str,
    file_id_1: str,
    file_id_2: str,
    method: str = "clap",
) -> dict:
    """
    Compute similarity between two audio files.

    Args:
        task_id: Task UUID
        file_id_1: First audio file UUID
        file_id_2: Second audio file UUID
        method: Similarity method (clap or features)

    Returns:
        Similarity results
    """
    import numpy as np
    import soundfile as sf

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.ml.registry import model_registry
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        with SessionManager() as db:
            # Get audio files
            file_1 = db.query(AudioFile).filter(AudioFile.id == file_id_1).first()
            file_2 = db.query(AudioFile).filter(AudioFile.id == file_id_2).first()

            if not file_1 or not file_2:
                raise ValueError("One or both audio files not found")

            # Download files
            temp_path_1 = os.path.join(settings.UPLOAD_DIR, f"sim_{file_id_1}.tmp")
            temp_path_2 = os.path.join(settings.UPLOAD_DIR, f"sim_{file_id_2}.tmp")
            os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(file_1.storage_path),
                temp_path_1,
            )
            minio_service.download_file(
                settings.MINIO_BUCKET_AUDIO,
                os.path.basename(file_2.storage_path),
                temp_path_2,
            )

            update_task_status(task_id, TaskStatus.PROCESSING, progress=30)

            # Load audio
            audio_1, sr_1 = sf.read(temp_path_1)
            audio_2, sr_2 = sf.read(temp_path_2)

            # Convert to mono
            if len(audio_1.shape) > 1:
                audio_1 = np.mean(audio_1, axis=1)
            if len(audio_2.shape) > 1:
                audio_2 = np.mean(audio_2, axis=1)

            update_task_status(task_id, TaskStatus.PROCESSING, progress=50)

            if method == "clap":
                # CLAP similarity
                clap = model_registry.get("clap")

                embed_1 = clap.get_audio_embedding(audio_1, sr_1)
                embed_2 = clap.get_audio_embedding(audio_2, sr_2)

                # Cosine similarity
                similarity = float(
                    np.dot(embed_1, embed_2) / (np.linalg.norm(embed_1) * np.linalg.norm(embed_2))
                )
                # Scale to 0-1
                similarity = (similarity + 1) / 2

            else:
                # Feature-based similarity
                from app.ml.models.essentia_wrapper import essentia_wrapper

                similarity = essentia_wrapper.compute_similarity(audio_1, audio_2, sr_1)

            # Cleanup
            if os.path.exists(temp_path_1):
                os.remove(temp_path_1)
            if os.path.exists(temp_path_2):
                os.remove(temp_path_2)

            result = {
                "file_id_1": str(file_id_1),
                "file_id_2": str(file_id_2),
                "similarity": similarity,
                "method": method,
            }

            update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
            return result

    except Exception as e:
        logger.error(f"Similarity computation failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise


@shared_task(queue="embedding")
def get_clap_text_embedding(text: str) -> list[float]:
    """
    Generate CLAP text embedding for semantic audio search.

    This task runs on the embedding worker where CLAP model is loaded.
    Used by the search API to convert text queries to embeddings for
    vector similarity search against audio embeddings in OpenSearch.

    Args:
        text: Text query to embed

    Returns:
        512-dimensional CLAP text embedding as a list
    """
    from app.ml.registry import model_registry

    try:
        clap = model_registry.get("clap")
        embedding = clap.get_text_embedding(text)
        return embedding.tolist()
    except Exception as e:
        logger.error(f"CLAP text embedding failed: {e}")
        raise
