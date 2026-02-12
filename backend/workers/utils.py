"""
Worker Utilities

Shared helper functions for Celery worker tasks.
"""

from datetime import datetime

from app.core.constants import TaskStatus


def update_task_status(
    task_id: str,
    status: str,
    progress: float = 0,
    result: dict | None = None,
    error: str | None = None,
    message: str | None = None,
):
    """Update task status in database.

    Args:
        task_id: Task UUID
        status: Task status (PENDING, PROCESSING, COMPLETED, FAILED)
        progress: Progress percentage (0-100)
        result: Final result dict (set on completion)
        error: Error message (set on failure)
        message: Progress message (stored in result.message during processing)
    """
    from app.db.models.task import Task
    from app.db.session import SessionManager

    with SessionManager() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        if task:
            task.status = status
            task.progress = progress
            if result:
                task.result = result
            elif message and status == TaskStatus.PROCESSING:
                # Store progress message in result JSONB during processing
                task.result = {"message": message}
            if error:
                task.error = error
            if status == TaskStatus.PROCESSING and not task.started_at:
                task.started_at = datetime.utcnow()
            if status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                task.completed_at = datetime.utcnow()
            db.commit()
