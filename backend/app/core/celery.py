"""The Celery app (`celery -A app.core.celery`). Queues `cpu` and `gpu` (plan 3.5), `query`,
and `engine` for the jobs that wait on the audio engine.

The database is the source of truth for job state, so results are ignored by default. Three tasks
have a result, which the Redis result backend keeps briefly: `openaudio.embed_text` on the `query`
queue, which the API waits on for a search, and `openaudio.verify_original` and
`openaudio.delete_recordings`, which it polls.
https://docs.celeryq.dev/en/v5.7.0/userguide/tasks.html#ignore-results-you-don-t-want
"""

from __future__ import annotations

from threading import Event

from celery import Celery
from celery.signals import worker_shutting_down

from app.core.config import get_settings
from app.db.enums import JobKind
from app.jobs.params import ENGINE_KINDS

ENGINE_QUEUE = "engine"
# The queue of every job kind, each in one of them: a new kind says here who works on it.
QUEUE_KINDS: dict[str, frozenset[JobKind]] = {
    "cpu": frozenset(
        {
            JobKind.ingest,
            JobKind.url_import,
            JobKind.vad,
            JobKind.features,
            JobKind.enhance,
            JobKind.trim,
            JobKind.split_,
            JobKind.redact,
            JobKind.export,
            JobKind.cluster,
            JobKind.align,
            JobKind.voice,
            JobKind.fingerprint,
            JobKind.find_clip,
            JobKind.ask_text,
            # Parents: no task of their own; a batch is fanned out by a CPU worker.
            JobKind.analyze,
            JobKind.batch,
            JobKind.pipeline,
        }
    ),
    "gpu": frozenset(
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
    ),
    # A job that waits for the engine must not hold the GPU worker.
    ENGINE_QUEUE: ENGINE_KINDS,
}
_QUEUE_OF = {kind: queue for queue, kinds in QUEUE_KINDS.items() for kind in kinds}
assert set(_QUEUE_OF) == set(JobKind), "every job kind needs a queue"
assert len(_QUEUE_OF) == sum(map(len, QUEUE_KINDS.values())), "a job kind has two queues"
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
    return _QUEUE_OF[kind]


def worker_queues(timeout: float) -> dict[str, list[str]]:
    """The queues each worker that answers within `timeout` consumes, by worker name (one
    broadcast; empty when none answers). Broker errors are the caller's to handle.
    https://docs.celeryq.dev/en/v5.7.0/reference/celery.app.control.html"""
    replies = celery_app.control.inspect(timeout=timeout).active_queues() or {}
    return {name: sorted(q["name"] for q in queues) for name, queues in replies.items()}


# Set when this process is a worker that was told to stop. Celery then waits for the running tasks (warm
# shutdown), and Docker kills it after `stop_grace_period`: a job that only waits for the engine gives its
# message back instead (`context.WorkerStopping`). Prefork children do not get the signal; the engine's
# worker has a threads pool.
# https://docs.celeryq.dev/en/v5.7.0/userguide/signals.html#worker-shutting-down
_stopping = Event()


def _note_shutdown(**_: object) -> None:
    _stopping.set()


worker_shutting_down.connect(_note_shutdown)


def worker_stopping() -> bool:
    return _stopping.is_set()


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
        # outlast the longest task or a running job is delivered twice. Only a worker that was killed
        # leaves its message to this: one that is stopped gives it back (`worker_stopping`).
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
