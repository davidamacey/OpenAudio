"""
NLP Tasks

Celery tasks for NLP/LLM-based processing.
Currently a placeholder for future LLM integration.
"""

import logging
from datetime import datetime

from celery import shared_task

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


@shared_task(bind=True, queue="nlp")
def process_text(
    self,
    task_id: str,
    text: str,
    operation: str = "summarize",
    **kwargs,
) -> dict:
    """
    Process text using NLP/LLM models.

    Currently a placeholder for future LLM-based processing tasks such as:
    - Transcription summarization
    - Speaker label suggestions
    - Audio content description

    Args:
        task_id: Task UUID
        text: Input text to process
        operation: NLP operation to perform
        **kwargs: Additional operation-specific parameters

    Returns:
        Processing results
    """
    update_task_status(task_id, TaskStatus.PROCESSING, progress=0)

    try:
        logger.info(f"NLP task {task_id}: operation={operation}, text_length={len(text)}")

        # Placeholder - return input as-is
        result = {
            "task_id": task_id,
            "operation": operation,
            "input_length": len(text),
            "output": text,
            "message": "NLP processing not yet implemented",
        }

        update_task_status(task_id, TaskStatus.COMPLETED, progress=100, result=result)
        return result

    except Exception as e:
        logger.error(f"NLP processing failed: {e}")
        update_task_status(task_id, TaskStatus.FAILED, error=str(e))
        raise
