"""The Celery app (`celery -A app.core.celery`). Queues `cpu` and `gpu` (plan 3.5), `query`,
and `engine` for the jobs that wait on the audio engine.

The database is the source of truth for job state, so results are ignored by default. Three tasks
have a result, which the Redis result backend keeps briefly: `openaudio.embed_text` on the `query`
queue, which the API waits on for a search, and `openaudio.verify_original` and
`openaudio.delete_recordings`, which it polls.
https://docs.celeryq.dev/en/v5.7.0/userguide/tasks.html#ignore-results-you-don-t-want
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.db.enums import JobKind
from app.jobs.params import ENGINE_KINDS

GPU_KINDS = frozenset(
    {
        JobKind.diarization,
        JobKind.events,
        JobKind.emotion,
        JobKind.transcription,
        JobKind.separation,
        JobKind.language,
        JobKind.quality,
        JobKind.embed,
        JobKind.caption,
        JobKind.ask_audio,
    }
)
ENGINE_QUEUE = "engine"
assert not ENGINE_KINDS & GPU_KINDS, "a job that waits for the engine must not hold the GPU worker"
EMBED_TEXT_TASK = "openaudio.embed_text"
QUERY_QUEUE = "query"
VERIFY_TASK = "openaudio.verify_original"
DELETE_TASK = "openaudio.delete_recordings"
# Not on the engine's queue, whose workers may all be waiting for the card this frees.
CANCEL_ENGINE_TASK = "openaudio.cancel_engine_jobs"
RESULT_TTL_S = 300
# Longest single job: a 4 h recording through transcription or separation on a small GPU.
TASK_TIME_LIMIT_S = 6 * 3600


def task_name(kind: JobKind) -> str:
    return f"openaudio.{kind.value}"


def queue_for(kind: JobKind) -> str:
    if kind in ENGINE_KINDS:
        return ENGINE_QUEUE
    return "gpu" if kind in GPU_KINDS else "cpu"


def worker_queues(timeout: float) -> dict[str, list[str]]:
    """The queues each worker that answers within `timeout` consumes, by worker name (one
    broadcast; empty when none answers). Broker errors are the caller's to handle.
    https://docs.celeryq.dev/en/v5.7.0/reference/celery.app.control.html"""
    replies = celery_app.control.inspect(timeout=timeout).active_queues() or {}
    return {name: sorted(q["name"] for q in queues) for name, queues in replies.items()}


def _make_app() -> Celery:
    settings = get_settings()
    app = Celery(
        "openaudio",
        broker=settings.redis_url,
        backend=settings.redis_url,
        include=["app.workers.tasks", "app.workers.verify", "app.workers.deletes"],
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        task_ignore_result=True,
        result_expires=RESULT_TTL_S,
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
        task_routes={
            **{task_name(kind): {"queue": queue_for(kind)} for kind in JobKind},
            EMBED_TEXT_TASK: {"queue": QUERY_QUEUE},
            VERIFY_TASK: {"queue": "cpu"},
            DELETE_TASK: {"queue": "cpu"},
            CANCEL_ENGINE_TASK: {"queue": "cpu"},
        },
        beat_schedule={
            "reap-stale-jobs": {"task": "openaudio.reap_stale_jobs", "schedule": 300.0},
        },
    )
    return app


celery_app = _make_app()
