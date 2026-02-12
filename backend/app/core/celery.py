"""
OpenAudio Celery Configuration

Celery application setup with queue routing for different task types.
"""

from celery import Celery

from app.core.config import settings

# Create Celery application
celery_app = Celery(
    "openaudio",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "workers.gpu_tasks",
        "workers.cpu_tasks",
        "workers.sam_tasks",
        "workers.enhance_tasks",
        "workers.embedding_tasks",
        "workers.export_tasks",
        "workers.download_tasks",
        "workers.nlp_tasks",
        "workers.utility_tasks",
    ],
)

# Celery configuration
celery_app.conf.update(
    # Serialization
    task_serializer=settings.CELERY_TASK_SERIALIZER,
    result_serializer=settings.CELERY_RESULT_SERIALIZER,
    accept_content=settings.CELERY_ACCEPT_CONTENT,
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Task execution
    task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Worker settings
    worker_prefetch_multiplier=settings.CELERY_WORKER_PREFETCH_MULTIPLIER,
    worker_concurrency=1,  # GPU tasks should run one at a time
    # Result backend
    result_expires=settings.TASK_RESULT_EXPIRES,
    result_extended=True,
    # Task routing
    task_routes={
        # GPU-intensive tasks (PyTorch)
        "workers.gpu_tasks.diarize_audio": {"queue": "gpu"},
        "workers.gpu_tasks.separate_sources": {"queue": "gpu"},
        # SAM Audio tasks (dedicated container)
        "workers.sam_tasks.separate_with_sam": {"queue": "sam"},
        # Enhancement tasks (dedicated container)
        "workers.enhance_tasks.enhance_audio": {"queue": "enhance"},
        "workers.gpu_tasks.extract_speaker_embedding": {"queue": "gpu"},
        # GPU tasks: BEATs, AST, Emotion2Vec+
        "workers.gpu_tasks.detect_events_beats": {"queue": "gpu"},
        "workers.gpu_tasks.detect_events_ast": {"queue": "gpu"},
        "workers.gpu_tasks.detect_emotions": {"queue": "gpu"},
        # CPU-intensive tasks
        "workers.cpu_tasks.detect_voice_activity": {"queue": "cpu"},
        "workers.cpu_tasks.align_audio": {"queue": "cpu"},
        "workers.cpu_tasks.extract_audio_features": {"queue": "cpu"},
        "workers.cpu_tasks.cluster_speakers": {"queue": "cpu"},
        "workers.cpu_tasks.analyze_audio_metrics": {"queue": "cpu"},
        # Embedding tasks (may use GPU)
        "workers.embedding_tasks.extract_clap_embedding": {"queue": "embedding"},
        "workers.embedding_tasks.extract_audio_embedding": {"queue": "embedding"},
        "workers.embedding_tasks.compute_similarity": {"queue": "embedding"},
        # Export tasks (I/O bound)
        "workers.export_tasks.export_region": {"queue": "export"},
        "workers.export_tasks.export_speaker": {"queue": "export"},
        "workers.export_tasks.export_event": {"queue": "export"},
        "workers.export_tasks.export_collection": {"queue": "export"},
        # Download tasks
        "workers.download_tasks.download_file": {"queue": "download"},
        # NLP tasks
        "workers.nlp_tasks.process_text": {"queue": "nlp"},
        # Utility tasks
        "workers.utility_tasks.cleanup_temp_files": {"queue": "utility"},
        "workers.utility_tasks.update_task_status": {"queue": "utility"},
    },
    # Queue definitions
    task_queues={
        "gpu": {
            "exchange": "gpu",
            "routing_key": "gpu",
        },
        "cpu": {
            "exchange": "cpu",
            "routing_key": "cpu",
        },
        "embedding": {
            "exchange": "embedding",
            "routing_key": "embedding",
        },
        "export": {
            "exchange": "export",
            "routing_key": "export",
        },
        "download": {
            "exchange": "download",
            "routing_key": "download",
        },
        "nlp": {
            "exchange": "nlp",
            "routing_key": "nlp",
        },
        "sam": {
            "exchange": "sam",
            "routing_key": "sam",
        },
        "enhance": {
            "exchange": "enhance",
            "routing_key": "enhance",
        },
        "utility": {
            "exchange": "utility",
            "routing_key": "utility",
        },
    },
    # Default queue
    task_default_queue="cpu",
    task_default_exchange="cpu",
    task_default_routing_key="cpu",
    # Task retry settings
    task_annotations={
        "*": {
            "max_retries": settings.TASK_MAX_RETRIES,
            "default_retry_delay": settings.TASK_RETRY_DELAY,
        }
    },
    # Beat scheduler (if needed for periodic tasks)
    beat_scheduler="celery.beat:PersistentScheduler",
    beat_schedule={
        # Clean up temporary files every hour
        "cleanup-temp-files": {
            "task": "workers.utility_tasks.cleanup_temp_files",
            "schedule": 3600.0,  # Every hour
        },
    },
)

# Task modules are explicitly listed in the include parameter above.
# autodiscover_tasks is not needed since worker modules don't follow
# the default 'tasks.py' naming convention.


def get_celery_app() -> Celery:
    """Get the Celery application instance."""
    return celery_app


# ---------------------------------------------------------------------------
# Automatic model download on worker startup
# ---------------------------------------------------------------------------
try:
    from celery.signals import worker_ready

    @worker_ready.connect
    def _preload_models(sender=None, **kwargs):  # noqa: ARG001
        """Download ML models required by this worker's queues on first start."""
        try:
            from app.ml.ensure_models import (
                _parse_queues_from_argv,
                ensure_models_for_queues,
            )

            queues = _parse_queues_from_argv()
            if queues:
                ensure_models_for_queues(queues)
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "Model pre-download failed (worker will continue)"
            )

except Exception:
    pass
