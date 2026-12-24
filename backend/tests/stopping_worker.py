"""A real Celery worker of this app for `test_worker_shutdown.py`: a broker of files instead of Redis, rows in
memory, and a handler that waits as one that waits for the engine does. The argument is the broker's folder. It
prints when the handler is at work, and the job's row at the end."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from app.core.celery import ENGINE_QUEUE, celery_app, task_name
from app.core.config import get_settings
from app.db.enums import JobKind
from app.jobs import claims
from app.workers import context, tasks
from tests.job_fakes import FakeDb, FakeJobs, scope

MESSAGE = str(UUID(int=7))


def say(line: str) -> None:
    print(line, file=sys.__stdout__, flush=True)  # the worker sends `sys.stdout` to its log


def main(folder: Path) -> None:
    fake = FakeJobs().install(pytest.MonkeyPatch())
    db = FakeDb(fake)
    job = fake.new(JobKind.understand, celery_id=MESSAGE, params={"steps": ["events"]})
    get_settings().scratch_dir = folder / "scratch"
    vars(context)["session_scope"] = lambda: scope(db)
    vars(claims)["record"] = lambda _queue: None

    def waits(ctx: Any) -> None:
        say("at work")
        while True:
            time.sleep(0.05)
            ctx.progress(0.5)

    vars(tasks)["load_handler"] = lambda _kind: waits
    queue = folder / "queue"
    queue.mkdir()
    celery_app.conf.update(
        broker_url="filesystem://",
        result_backend="disabled://",
        broker_transport_options={
            "data_folder_in": str(queue),
            "data_folder_out": str(queue),
            "control_folder": str(folder / "control"),
        },
        worker_enable_remote_control=False,
    )
    celery_app.send_task(
        task_name(job.kind), kwargs={"job_id": job.id}, queue=ENGINE_QUEUE, task_id=MESSAGE
    )
    worker = ["worker", "-Q", ENGINE_QUEUE, "--pool=threads", "--concurrency=4", "--loglevel=info"]
    try:
        celery_app.worker_main([*worker, "--without-gossip", "--without-mingle"])
    finally:
        say(f"row {job.status.value} {job.deliveries} {job.celery_id}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
