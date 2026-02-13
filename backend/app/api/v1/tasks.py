"""
Tasks API Endpoints

Task status and management operations.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.constants import TaskStatus
from app.db.session import get_db
from app.schemas.task import TaskResponse, TaskStatusResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/", response_model=list[TaskResponse])
async def list_tasks(
    skip: int = Query(0, ge=0, description="Number of items to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum items to return"),
    status_filter: str | None = Query(None, description="Filter by status"),
    task_type: str | None = Query(None, description="Filter by task type"),
    file_id: UUID | None = Query(None, description="Filter by file"),
    db: Session = Depends(get_db),
) -> list[TaskResponse]:
    """
    List all tasks.

    Supports filtering by status, type, and associated file.
    """
    from app.db.models.task import Task

    query = db.query(Task)

    if status_filter:
        query = query.filter(Task.status == status_filter)

    if task_type:
        query = query.filter(Task.task_type == task_type)

    if file_id:
        query = query.filter(Task.file_id == file_id)

    query = query.order_by(Task.created_at.desc())
    tasks = query.offset(skip).limit(limit).all()

    return [TaskResponse.model_validate(t) for t in tasks]


@router.get("/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(
    task_id: UUID,
    db: Session = Depends(get_db),
) -> TaskStatusResponse:
    """
    Get the status of a specific task.

    Returns detailed status information including progress and any errors.
    """
    from app.db.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    # Get Celery task info if available
    celery_info = None
    if task.celery_task_id:
        try:
            from celery.result import AsyncResult

            from app.core.celery import celery_app

            result = AsyncResult(task.celery_task_id, app=celery_app)
            celery_info = {
                "state": result.state,
                "ready": result.ready(),
                "successful": result.successful() if result.ready() else None,
                "failed": result.failed() if result.ready() else None,
            }

            # Update task status from Celery if different
            if result.state == "PROGRESS" and task.status != TaskStatus.PROCESSING:
                task.status = TaskStatus.PROCESSING
                task.progress = (
                    result.info.get("progress", 0) if isinstance(result.info, dict) else 0
                )
                db.commit()
            elif result.failed() and task.status != TaskStatus.FAILED:
                task.status = TaskStatus.FAILED
                task.error = str(result.result)
                db.commit()
            elif result.successful() and task.status != TaskStatus.COMPLETED:
                task.status = TaskStatus.COMPLETED
                task.result = result.result
                db.commit()
        except Exception as e:
            logger.debug(f"Could not fetch Celery task info: {e}")

    return TaskStatusResponse(
        id=task.id,
        task_type=task.task_type,
        status=task.status,
        progress=task.progress,
        file_id=task.file_id,
        created_at=task.created_at,
        updated_at=task.updated_at,
        started_at=task.started_at,
        completed_at=task.completed_at,
        error=task.error,
        result=task.result,
        celery_info=celery_info,
    )


@router.post("/{task_id}/cancel", status_code=status.HTTP_200_OK)
async def cancel_task(
    task_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Cancel a pending or running task.
    """
    from app.db.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel task with status: {task.status}",
        )

    # Revoke Celery task if running
    if task.celery_task_id:
        try:
            from app.core.celery import celery_app

            celery_app.control.revoke(task.celery_task_id, terminate=True)
        except Exception as e:
            # Log but don't fail - task may have already completed
            logger.warning(f"Could not revoke Celery task {task.celery_task_id}: {e}")

    # Update task status
    task.status = TaskStatus.CANCELLED
    db.commit()

    return {
        "task_id": str(task_id),
        "status": TaskStatus.CANCELLED,
        "message": "Task cancelled",
    }


@router.post("/{task_id}/retry", status_code=status.HTTP_202_ACCEPTED)
async def retry_task(
    task_id: UUID,
    db: Session = Depends(get_db),
) -> dict:
    """
    Retry a failed task.
    """
    from app.db.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    if task.status != TaskStatus.FAILED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Can only retry failed tasks. Current status: {task.status}",
        )

    # Reset task state
    task.status = TaskStatus.PENDING
    task.error = None
    task.result = None
    task.progress = 0
    task.started_at = None
    task.completed_at = None
    db.commit()

    # Resubmit based on task type
    celery_task = None

    if task.task_type == "diarization":
        from workers.gpu_tasks import diarize_audio

        celery_task = diarize_audio.delay(
            str(task.file_id),
            str(task.id),
            **task.parameters,
        )
    elif task.task_type == "event_detection":
        from workers.gpu_tasks import detect_sound_events

        celery_task = detect_sound_events.delay(
            str(task.file_id),
            str(task.id),
            **task.parameters,
        )
    elif task.task_type == "separation":
        from workers.sam_tasks import separate_with_sam

        celery_task = separate_with_sam.delay(
            str(task.file_id),
            str(task.id),
            **task.parameters,
        )
    elif task.task_type == "enhancement":
        from workers.enhance_tasks import enhance_audio

        celery_task = enhance_audio.delay(
            str(task.file_id),
            str(task.id),
            **task.parameters,
        )
    elif task.task_type == "feature_extraction":
        from workers.cpu_tasks import extract_audio_features

        celery_task = extract_audio_features.delay(
            str(task.file_id),
            str(task.id),
            **task.parameters,
        )
    elif task.task_type == "export_region":
        from workers.export_tasks import export_region

        celery_task = export_region.delay(
            str(task.file_id),
            str(task.id),
            **task.parameters,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown task type: {task.task_type}",
        )

    if celery_task:
        task.celery_task_id = celery_task.id
        db.commit()

    return {
        "task_id": str(task_id),
        "status": TaskStatus.PENDING,
        "message": "Task resubmitted",
    }


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    """
    Delete a task record.

    Only completed, failed, or cancelled tasks can be deleted.
    """
    from app.db.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    if task.status in [TaskStatus.PENDING, TaskStatus.PROCESSING]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete pending or processing tasks. Cancel first.",
        )

    db.delete(task)
    db.commit()


@router.get("/stats/summary")
async def get_task_stats(
    db: Session = Depends(get_db),
) -> dict:
    """
    Get task statistics summary.
    """
    from sqlalchemy import func

    from app.db.models.task import Task

    # Count by status
    status_counts = (
        db.query(Task.status, func.count(Task.id).label("count")).group_by(Task.status).all()
    )

    # Count by type
    type_counts = (
        db.query(Task.task_type, func.count(Task.id).label("count")).group_by(Task.task_type).all()
    )

    # Recent tasks
    recent = db.query(Task).order_by(Task.created_at.desc()).limit(5).all()

    return {
        "by_status": {s.status: s.count for s in status_counts},
        "by_type": {t.task_type: t.count for t in type_counts},
        "total": sum(s.count for s in status_counts),
        "recent": [
            {
                "id": str(t.id),
                "type": t.task_type,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t in recent
        ],
    }
