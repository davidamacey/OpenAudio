"""The Celery app (`celery -A app.core.celery`). Two queues: `cpu` and `gpu` (plan 3.5).

The database is the source of truth for job state, so no result backend is used.
https://docs.celeryq.dev/en/v5.5.0/userguide/configuration.html
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.db.enums import JobKind

GPU_KINDS = frozenset(
    {
        JobKind.diarization,
        JobKind.events,
        JobKind.emotion,
        JobKind.transcription,
        JobKind.separation,
    }
)
# Longest single job: a 4 h recording through transcription or separation on a small GPU.
TASK_TIME_LIMIT_S = 6 * 3600


def task_name(kind: JobKind) -> str:
    return f"openaudio.{kind.value}"


def queue_for(kind: JobKind) -> str:
    return "gpu" if kind in GPU_KINDS else "cpu"


def _make_app() -> Celery:
    settings = get_settings()
    app = Celery("openaudio", broker=settings.redis_url, include=["app.workers.tasks"])
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        task_ignore_result=True,
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_time_limit=TASK_TIME_LIMIT_S,
        task_soft_time_limit=TASK_TIME_LIMIT_S - 600,
        # With acks_late, Redis redelivers a task not acked within the visibility timeout; it must
        # outlast the longest task or a running job is delivered twice.
        broker_transport_options={"visibility_timeout": TASK_TIME_LIMIT_S + 600},
        broker_connection_retry_on_startup=True,
        task_default_queue="cpu",
        task_routes={task_name(kind): {"queue": queue_for(kind)} for kind in JobKind},
        beat_schedule={
            "reap-stale-jobs": {"task": "openaudio.reap_stale_jobs", "schedule": 300.0},
        },
    )
    return app


celery_app = _make_app()
