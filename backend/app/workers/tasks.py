"""Celery tasks: one per runnable job kind, named `openaudio.<kind>`, each taking only `job_id`.

Handlers are imported when a task runs, so the CPU worker never imports a GPU library and the GPU
worker never imports what it does not run.
"""

from __future__ import annotations

import importlib
import logging
from datetime import timedelta
from typing import Any

from celery.signals import worker_ready

from app.core.celery import (
    CANCEL_ENGINE_TASK,
    EMBED_TEXT_TASK,
    ENGINE_QUEUE,
    TASK_TIME_LIMIT_S,
    celery_app,
    task_name,
)
from app.core.config import get_settings
from app.db.enums import TERMINAL_STATUSES, JobKind, JobStatus
from app.db.session import session_scope
from app.jobs import claims, flow
from app.jobs.params import PARENT_KINDS
from app.ml import catalog
from app.workers.context import Handler, execute

# kind -> "module:function" under app.workers.handlers
HANDLERS: dict[JobKind, str] = {
    JobKind.ingest: "ingest:run_ingest",
    JobKind.url_import: "ingest:run_url_import",
    JobKind.vad: "analysis:run_vad",
    JobKind.diarization: "analysis:run_diarization",
    JobKind.events: "analysis:run_events",
    JobKind.emotion: "analysis:run_emotion",
    JobKind.transcription: "language:run_transcription",
    JobKind.features: "analysis:run_features",
    JobKind.enhance: "sound_tools:run_clean",
    JobKind.separation: "sound_tools:run_separate",
    JobKind.trim: "editing:run_trim",
    JobKind.split_: "editing:run_split",
    JobKind.redact: "editing:run_redact",
    JobKind.export: "exporting:run_export",
    JobKind.cluster: "collections:run_cluster",
    JobKind.align: "collections:run_align",
    JobKind.language: "language:run_language",
    JobKind.quality: "measures:run_quality",
    JobKind.voice: "measures:run_voice",
    JobKind.embed: "search:run_embed",
    JobKind.fingerprint: "fingerprints:run_fingerprint",
    JobKind.find_clip: "fingerprints:run_find_clip",
    JobKind.caption: "asking:run_caption",
    JobKind.ask_audio: "asking:run_ask",
    JobKind.ask_text: "asking:run_ask",
    JobKind.understand: "understand:run_understand",
}
RUNNABLE = frozenset(JobKind) - PARENT_KINDS
assert set(HANDLERS) == RUNNABLE, "every runnable job kind needs a handler"

log = logging.getLogger(__name__)

# A job enqueued this long ago and still queued, on a queue a worker consumes but has taken no job
# from for as long, was lost (its message dropped by the broker).
QUEUED_GRACE = timedelta(hours=12)


def load_handler(kind: JobKind) -> Handler:
    module, func = HANDLERS[kind].split(":")
    handler: Handler = getattr(importlib.import_module(f"app.workers.handlers.{module}"), func)
    return handler


def _make_task(kind: JobKind) -> Any:
    def run(self: Any, job_id: int) -> None:
        execute(job_id, load_handler(kind), self.request.id)

    run.__name__ = f"run_{kind.value}"
    return celery_app.task(
        name=task_name(kind), bind=True, acks_late=True, reject_on_worker_lost=True
    )(run)


TASKS: dict[JobKind, Any] = {kind: _make_task(kind) for kind in sorted(RUNNABLE)}


# The one task with a result (the API waits for it); it never retries, the API answers 503 instead.
@celery_app.task(name=EMBED_TEXT_TASK, ignore_result=False, acks_late=False, time_limit=60)
def embed_text(text: str) -> list[float]:
    from app.workers.handlers.search import embed_text as embed

    return embed(text)


@celery_app.task(name=CANCEL_ENGINE_TASK, bind=True, max_retries=5, default_retry_delay=60)
def cancel_engine_jobs(self: Any, job_ids: list[str]) -> None:
    """Stop jobs in the engine that nobody waits for any more (`flow` sends it when they end)."""
    from app.workers.engine_job import cancel_jobs

    left = cancel_jobs(job_ids)
    if left:
        raise self.retry(kwargs={"job_ids": left})


@worker_ready.connect
def report_gpu_budget(**_: object) -> None:
    catalog.publish_gpu()


@worker_ready.connect
def preload_query_model(**_: object) -> None:
    if not get_settings().query_preload:
        return
    from app.ml.runners._common import MissingModel
    from app.workers.handlers.search import embed_text as embed

    try:
        embed("warm up")
    except MissingModel as exc:
        log.warning("search is unavailable: %s", exc)


@celery_app.task(name=flow.FAN_OUT_TASK, acks_late=True, reject_on_worker_lost=True)
def fan_out_batch(job_id: int) -> None:
    """Create a batch's children and start its first wave (`work.expand_batch`). A failure ends
    the batch with its message instead of leaving it queued for the reaper."""
    from app.services.work import expand_batch

    claims.record(flow.FAN_OUT_QUEUE)
    try:
        with session_scope() as db:
            expand_batch(db, job_id)
    except Exception as exc:  # any failure must end the batch, with its message
        log.exception("batch job %s could not start", job_id)
        with session_scope() as db:
            job = flow.lock_lineage(db, job_id)
            if job is not None and job.status not in TERMINAL_STATUSES:
                flow.finish(db, job, JobStatus.failed, error=f"{type(exc).__name__}: {exc}")


@celery_app.task(name="openaudio.reap_stale_jobs")
def reap_stale_jobs() -> int:
    """Fail lost jobs. Which queues the workers consume, and whether each is being worked, are
    read first; when either cannot be read, nothing is reaped this run (a lost job waits for the
    next run, a live one is never failed on a guess)."""
    consumed = claims.consumed_queues()
    if consumed is None:
        log.warning(
            "the reaper could not ask the workers which queues they consume; reaping nothing"
        )
        return 0
    idle = claims.idle_queues(flow.queues(), QUEUED_GRACE, consumed)
    if idle is None:
        log.warning("the reaper could not read the queue claims from Redis; reaping nothing")
        return 0
    with session_scope() as db:
        return flow.reap_stale(
            db,
            queued_for=QUEUED_GRACE,
            running_for=timedelta(seconds=TASK_TIME_LIMIT_S + 600),
            idle_queues=idle,
        )


@celery_app.task(name="openaudio.resend_lost_engine_jobs")
def resend_lost_engine_jobs() -> int:
    """Send the engine's jobs again whose worker was killed, while the engine still has their work. The
    reaper would only see them after the longest a job may run. Other kinds stay with it: their work is
    lost with the worker, and the GPU worker cannot answer while a model runs."""
    with session_scope() as db:
        seen = flow.running_engine_tasks(db)
    if not seen:
        return 0
    at_work = claims.tasks_at_work(ENGINE_QUEUE)
    if at_work is None:
        log.info(
            "no word from the engine's workers; %d running jobs are looked at later", len(seen)
        )
        return 0
    with session_scope() as db:
        sent = flow.resend_lost(db, seen, at_work)
    if sent:
        log.warning("%d jobs of the engine are sent again: no worker runs them", sent)
    return sent
