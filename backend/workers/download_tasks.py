"""
Download Tasks

Celery tasks for downloading and processing audio files.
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


@shared_task(bind=True, queue="download")
def download_file(
    self,
    url: str,
    task_id: str,
    collection_id: str | None = None,
    filename: str | None = None,
    callback_url: str | None = None,
) -> dict:
    """
    Download an audio file from a URL and store it.

    Args:
        url: URL to download from
        task_id: Task UUID
        collection_id: Optional collection to add the file to
        filename: Optional filename override
        callback_url: Optional webhook URL for completion notification

    Returns:
        Download results with file ID
    """
    import uuid

    import httpx

    from app.db.models.audio_file import AudioFile
    from app.db.session import SessionManager
    from app.services.minio_service import minio_service

    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        # Determine filename
        if not filename:
            filename = os.path.basename(url.split("?")[0]) or f"download_{uuid.uuid4().hex[:8]}.wav"

        # Download to temp file
        temp_path = os.path.join(settings.UPLOAD_DIR, f"download_{task_id}_{filename}")
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

        logger.info(f"Downloading {url} to {temp_path}")

        with httpx.Client(timeout=300.0, follow_redirects=True) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                total = int(response.headers.get("content-length", 0))
                downloaded = 0

                with open(temp_path, "wb") as f:
                    for chunk in response.iter_bytes(chunk_size=8192):
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total > 0:
                            progress = min(70, (downloaded / total) * 70)
                            update_task_status(task_id, TaskStatus.PROCESSING, progress=progress)

        update_task_status(task_id, TaskStatus.PROCESSING, progress=70)

        # Upload to MinIO
        storage_path = f"downloads/{task_id}/{filename}"
        minio_service.upload_file(
            temp_path,
            settings.MINIO_BUCKET_AUDIO,
            storage_path,
        )

        update_task_status(task_id, TaskStatus.PROCESSING, progress=85)

        # Create database record
        file_id = None
        with SessionManager() as db:
            audio_file = AudioFile(
                original_filename=filename,
                storage_path=storage_path,
                collection_id=collection_id,
                name=os.path.splitext(filename)[0],
            )
            db.add(audio_file)
            db.commit()
            db.refresh(audio_file)
            file_id = str(audio_file.id)

        # Cleanup temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)

        # Send callback if requested
        if callback_url:
            try:
                with httpx.Client(timeout=30.0) as client:
                    client.post(
                        callback_url,
                        json={
                            "task_id": task_id,
                            "file_id": file_id,
                            "status": "completed",
                            "filename": filename,
                        },
                    )
            except Exception as cb_err:
                logger.warning(f"Callback failed: {cb_err}")

        result = {
            "file_id": file_id,
            "filename": filename,
            "storage_path": storage_path,
            "collection_id": collection_id,
        }

        update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
        return result

    except Exception as e:
        logger.error(f"Download failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
