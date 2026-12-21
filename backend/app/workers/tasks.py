"""Celery tasks: one per runnable job kind, named `openaudio.<kind>`, each taking only `job_id`.

Handlers are imported when a task runs, so the CPU worker never imports a GPU library and the GPU
worker never imports what it does not run.
"""

from __future__ import annotations

import importlib
from datetime import timedelta
from typing import Any

from app.core.celery import TASK_TIME_LIMIT_S, celery_app, task_name
from app.db.enums import JobKind
from app.db.session import session_scope
from app.jobs import flow
from app.jobs.params import PARENT_KINDS
from app.workers.context import Handler, execute

# kind -> "module:function" under app.workers.handlers
HANDLERS: dict[JobKind, str] = {
    JobKind.ingest: "ingest:run_ingest",
    JobKind.url_import: "ingest:run_url_import",
    JobKind.vad: "analysis:run_vad",
    JobKind.diarization: "analysis:run_diarization",
    JobKind.events: "analysis:run_events",
    JobKind.emotion: "analysis:run_emotion",
    JobKind.transcription: "analysis:run_transcription",
    JobKind.features: "analysis:run_features",
    JobKind.enhance: "editing:run_clean",
    JobKind.separation: "editing:run_separate",
    JobKind.trim: "editing:run_trim",
    JobKind.split_: "editing:run_split",
    JobKind.redact: "editing:run_redact",
    JobKind.export: "exporting:run_export",
    JobKind.cluster: "collections:run_cluster",
    JobKind.align: "collections:run_align",
}
RUNNABLE = frozenset(JobKind) - PARENT_KINDS
assert set(HANDLERS) == RUNNABLE, "every runnable job kind needs a handler"

# A job enqueued this long ago and still queued was lost (broker down, no worker for its queue).
QUEUED_GRACE = timedelta(hours=12)


def load_handler(kind: JobKind) -> Handler:
    module, func = HANDLERS[kind].split(":")
    handler: Handler = getattr(importlib.import_module(f"app.workers.handlers.{module}"), func)
    return handler


def _make_task(kind: JobKind) -> Any:
    def run(job_id: int) -> None:
        execute(job_id, load_handler(kind))

    run.__name__ = f"run_{kind.value}"
    return celery_app.task(name=task_name(kind), acks_late=True, reject_on_worker_lost=True)(run)


TASKS: dict[JobKind, Any] = {kind: _make_task(kind) for kind in sorted(RUNNABLE)}


@celery_app.task(name="openaudio.reap_stale_jobs")
def reap_stale_jobs() -> int:
    with session_scope() as db:
        return flow.reap_stale(
            db,
            queued_for=QUEUED_GRACE,
            running_for=timedelta(seconds=TASK_TIME_LIMIT_S + 600),
        )
