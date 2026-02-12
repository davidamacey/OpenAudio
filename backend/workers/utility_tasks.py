"""
Utility Tasks

Celery tasks for maintenance and utility operations.
"""

import logging
import os
import time
from datetime import datetime

from celery import shared_task

from app.core.config import settings
from app.core.constants import TaskStatus

logger = logging.getLogger(__name__)


@shared_task(bind=True, queue="utility")
def cleanup_temp_files(self) -> dict:
    """
    Clean up temporary files older than 24 hours.

    This task is scheduled to run hourly via Celery Beat.

    Returns:
        Cleanup results
    """
    temp_dir = getattr(settings, "TEMP_DIR", "/app/temp")
    upload_dir = getattr(settings, "UPLOAD_DIR", "/app/uploads")
    max_age_seconds = 24 * 3600  # 24 hours
    now = time.time()
    removed_count = 0
    freed_bytes = 0
    errors = []

    for directory in [temp_dir, upload_dir]:
        if not os.path.exists(directory):
            continue

        try:
            for filename in os.listdir(directory):
                filepath = os.path.join(directory, filename)

                # Only clean temp files (with .tmp extension or temp_ prefix)
                if not (filename.endswith(".tmp") or filename.startswith("temp_")):
                    continue

                try:
                    if os.path.isfile(filepath):
                        file_age = now - os.path.getmtime(filepath)
                        if file_age > max_age_seconds:
                            file_size = os.path.getsize(filepath)
                            os.remove(filepath)
                            removed_count += 1
                            freed_bytes += file_size
                            logger.debug(f"Removed temp file: {filepath}")
                except OSError as e:
                    errors.append(f"{filepath}: {e}")
                    logger.warning(f"Failed to remove {filepath}: {e}")
        except OSError as e:
            errors.append(f"{directory}: {e}")
            logger.warning(f"Failed to scan directory {directory}: {e}")

    result = {
        "removed_count": removed_count,
        "freed_bytes": freed_bytes,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        "errors": errors[:10] if errors else [],
        "timestamp": datetime.utcnow().isoformat(),
    }

    logger.info(
        f"Temp cleanup: removed {removed_count} files, freed {result['freed_mb']}MB"
    )
    return result


@shared_task(bind=True, queue="utility")
def update_task_status(
    self,
    task_id: str,
    status: str,
    progress: float = 0,
    error: str | None = None,
) -> dict:
    """
    Update task status in database.

    Can be called as a standalone task for async status updates.

    Args:
        task_id: Task UUID
        status: New status
        progress: Progress percentage (0-100)
        error: Error message if failed

    Returns:
        Update confirmation
    """
    from app.db.models.task import Task
    from app.db.session import SessionManager

    try:
        with SessionManager() as db:
            task = db.query(Task).filter(Task.id == task_id).first()
            if task:
                task.status = status
                task.progress = progress
                if error:
                    task.error = error
                if status == TaskStatus.PROCESSING and not task.started_at:
                    task.started_at = datetime.utcnow()
                if status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                    task.completed_at = datetime.utcnow()
                db.commit()

                return {
                    "task_id": task_id,
                    "status": status,
                    "progress": progress,
                    "updated": True,
                }
            else:
                return {
                    "task_id": task_id,
                    "updated": False,
                    "error": "Task not found",
                }

    except Exception as e:
        logger.error(f"Failed to update task status: {e}")
        return {
            "task_id": task_id,
            "updated": False,
            "error": str(e),
        }
