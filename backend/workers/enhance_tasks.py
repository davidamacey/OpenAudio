"""
Enhancement Tasks

Celery tasks for audio enhancement using DeepFilterNet.
Runs in a dedicated container with the DeepFilterNet Rust binary.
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


@shared_task(bind=True, queue="enhance")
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
