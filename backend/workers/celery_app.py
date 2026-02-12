"""
Celery Application Configuration

Main Celery app configuration for OpenAudio workers.
"""

import os

# Import settings
import sys

from celery import Celery

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import settings

# Create Celery application
celery_app = Celery(
    "openaudio",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "workers.gpu_tasks",
        "workers.cpu_tasks",
        "workers.embedding_tasks",
        "workers.export_tasks",
        "workers.sam_tasks",
        "workers.enhance_tasks",
        "workers.download_tasks",
        "workers.nlp_tasks",
        "workers.utility_tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Task execution
    task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Worker settings
    worker_prefetch_multiplier=1,
    worker_concurrency=1,
    # Result backend
    result_expires=settings.TASK_RESULT_EXPIRES,
    result_extended=True,
    # Task routing
    task_routes={
        "workers.gpu_tasks.*": {"queue": "gpu"},
        "workers.cpu_tasks.*": {"queue": "cpu"},
        "workers.embedding_tasks.*": {"queue": "embedding"},
        "workers.export_tasks.*": {"queue": "export"},
        "workers.sam_tasks.*": {"queue": "sam"},
        "workers.enhance_tasks.*": {"queue": "enhance"},
        "workers.download_tasks.*": {"queue": "download"},
        "workers.nlp_tasks.*": {"queue": "nlp"},
        "workers.utility_tasks.*": {"queue": "utility"},
    },
    # Default queue
    task_default_queue="cpu",
)

# Auto-discover tasks
celery_app.autodiscover_tasks()


if __name__ == "__main__":
    celery_app.start()
