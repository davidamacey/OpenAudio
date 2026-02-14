"""
Plugin API Endpoints

API for integration with OpenTranscribe and other external services.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import TaskStatus
from app.core.url_validation import validate_url
from app.db.session import get_db

router = APIRouter()


def verify_api_key(x_api_key: str | None = Header(None)) -> str:
    """
    Verify the API key for plugin access.
    """
    if not settings.PLUGIN_API_KEY:
        if settings.ENVIRONMENT == "production":
            raise HTTPException(
                status_code=status.HTTP_501_NOT_IMPLEMENTED,
                detail="Plugin API key not configured. Set PLUGIN_API_KEY in production.",
            )
        return "development"

    if not x_api_key or x_api_key != settings.PLUGIN_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )
    return x_api_key


@router.post("/diarize")
async def plugin_diarize(
    audio_url: str,
    callback_url: str | None = None,
    min_speakers: int | None = None,
    max_speakers: int | None = None,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> dict:
    """
    Plugin endpoint for diarization.

    Accepts an audio URL, downloads the file, runs diarization,
    and optionally posts results to a callback URL.
    """
    try:
        validate_url(audio_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    from app.db.models.task import Task

    # Create task record
    task = Task(
        task_type="plugin_diarization",
        status=TaskStatus.PENDING,
        parameters={
            "audio_url": audio_url,
            "callback_url": callback_url,
            "min_speakers": min_speakers,
            "max_speakers": max_speakers,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit task (downloads file first, then diarizes)
    from workers.download_tasks import download_file

    celery_task = download_file.delay(
        audio_url,
        str(task.id),
        callback_url=callback_url,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "status": TaskStatus.PENDING,
        "message": "Diarization task submitted",
    }


@router.post("/detect-events")
async def plugin_detect_events(
    audio_url: str,
    callback_url: str | None = None,
    confidence_threshold: float = 0.3,
    custom_categories: list[str] | None = None,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> dict:
    """
    Plugin endpoint for sound event detection.

    Accepts an audio URL, downloads the file, runs event detection,
    and optionally posts results to a callback URL.
    """
    try:
        validate_url(audio_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    from app.db.models.task import Task

    # Create task record
    task = Task(
        task_type="plugin_event_detection",
        status=TaskStatus.PENDING,
        parameters={
            "audio_url": audio_url,
            "callback_url": callback_url,
            "confidence_threshold": confidence_threshold,
            "custom_categories": custom_categories,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit task
    from workers.download_tasks import download_file

    celery_task = download_file.delay(
        audio_url,
        str(task.id),
        callback_url=callback_url,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "status": TaskStatus.PENDING,
        "message": "Event detection task submitted",
    }


@router.post("/separate")
async def plugin_separate(
    audio_url: str,
    callback_url: str | None = None,
    model: str = "sam_audio",
    stems: list[str] | None = None,
    text_prompt: str | None = None,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> dict:
    """
    Plugin endpoint for source separation.

    Accepts an audio URL, downloads the file, runs separation,
    and optionally posts results to a callback URL.
    """
    try:
        validate_url(audio_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    from app.db.models.task import Task

    # Create task record
    task = Task(
        task_type="plugin_separation",
        status=TaskStatus.PENDING,
        parameters={
            "audio_url": audio_url,
            "callback_url": callback_url,
            "model": model,
            "stems": stems,
            "text_prompt": text_prompt,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit task
    from workers.download_tasks import download_file

    celery_task = download_file.delay(
        audio_url,
        str(task.id),
        callback_url=callback_url,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "status": TaskStatus.PENDING,
        "message": "Separation task submitted",
    }


@router.post("/enhance")
async def plugin_enhance(
    audio_url: str,
    callback_url: str | None = None,
    noise_reduction: float = 1.0,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> dict:
    """
    Plugin endpoint for audio enhancement.

    Accepts an audio URL, downloads the file, runs enhancement,
    and optionally posts results to a callback URL.
    """
    try:
        validate_url(audio_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    from app.db.models.task import Task

    # Create task record
    task = Task(
        task_type="plugin_enhancement",
        status=TaskStatus.PENDING,
        parameters={
            "audio_url": audio_url,
            "callback_url": callback_url,
            "noise_reduction": noise_reduction,
        },
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Submit task
    from workers.download_tasks import download_file

    celery_task = download_file.delay(
        audio_url,
        str(task.id),
        callback_url=callback_url,
    )

    task.celery_task_id = celery_task.id
    db.commit()

    return {
        "task_id": str(task.id),
        "status": TaskStatus.PENDING,
        "message": "Enhancement task submitted",
    }


@router.get("/status/{task_id}")
async def plugin_task_status(
    task_id: UUID,
    api_key: str = Depends(verify_api_key),
    db: Session = Depends(get_db),
) -> dict:
    """
    Get status of a plugin task.
    """
    from app.db.models.task import Task

    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    response = {
        "task_id": str(task.id),
        "status": task.status,
        "progress": task.progress,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }

    if task.status == TaskStatus.COMPLETED and task.result:
        response["result"] = task.result

    if task.status == TaskStatus.FAILED and task.error:
        response["error"] = task.error

    return response


@router.post("/webhook/test")
async def test_webhook(
    callback_url: str,
    api_key: str = Depends(verify_api_key),
) -> dict:
    """
    Test a webhook callback URL.

    Sends a test payload to verify the callback endpoint is working.
    """
    import httpx

    try:
        validate_url(callback_url)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    test_payload = {
        "event": "test",
        "message": "OpenAudio webhook test",
        "timestamp": "2024-01-01T00:00:00Z",
    }

    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                callback_url,
                json=test_payload,
                timeout=10.0,
            )
            return {
                "success": response.is_success,
                "status_code": response.status_code,
                "message": "Webhook test completed",
            }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "message": "Webhook test failed",
        }


@router.get("/health")
async def plugin_health(
    api_key: str = Depends(verify_api_key),
) -> dict:
    """
    Plugin API health check.

    Returns the status of the plugin API and available services.
    """
    return {
        "status": "healthy",
        "api_version": "1.0.0",
        "services": {
            "diarization": True,
            "event_detection": True,
            "separation": True,
            "enhancement": True,
        },
    }
