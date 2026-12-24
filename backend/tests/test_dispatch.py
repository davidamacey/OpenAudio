"""One dispatch table for every job kind (A5, BE H4, L10): every runnable kind has a task whose
signature accepts exactly what dispatch sends, a handler that imports, a queue, and a params model."""

from __future__ import annotations

import inspect
from typing import cast

import pytest
from sqlalchemy.orm import Session

from app.core.celery import QUEUE_KINDS, celery_app, queue_for, task_name
from app.db.enums import JobKind
from app.db.models import Job
from app.jobs import flow
from app.jobs.params import (
    ENGINE_KINDS,
    JOB_PARAMS,
    PARENT_KINDS,
    STEP_KINDS,
    STEP_ORDER,
    validate,
)
from app.workers import tasks

RUNNABLE = sorted(set(JobKind) - PARENT_KINDS)


@pytest.mark.parametrize("kind", RUNNABLE)
def test_every_runnable_kind_binds_the_kwargs_dispatch_sends(kind: JobKind) -> None:
    task = celery_app.tasks[task_name(kind)]
    inspect.signature(task.run).bind(job_id=1)
    with pytest.raises(TypeError):
        inspect.signature(task.run).bind(job_id=1, model="yamnet")


@pytest.mark.parametrize("kind", RUNNABLE)
def test_every_runnable_kind_has_an_importable_handler(kind: JobKind) -> None:
    assert callable(tasks.load_handler(kind))


def test_every_kind_has_a_params_model_and_parents_have_no_task() -> None:
    assert set(JOB_PARAMS) == set(JobKind)
    for kind in PARENT_KINDS:
        assert task_name(kind) not in celery_app.tasks


def test_queues_and_routes() -> None:
    routes = celery_app.conf.task_routes
    for kind in JobKind:
        assert routes[task_name(kind)] == {"queue": queue_for(kind)}
    assert queue_for(JobKind.diarization) == "gpu"
    assert queue_for(JobKind.vad) == "cpu"
    assert queue_for(JobKind.enhance) == "cpu"
    assert queue_for(JobKind.separation) == "gpu"
    assert queue_for(JobKind.understand) == "engine", "a job that waits holds no GPU worker"
    assert "openaudio.reap_stale_jobs" in celery_app.tasks


def test_queue_of_every_kind() -> None:
    """Exactly one, and none by default: a kind nobody placed would run on the CPU worker unnoticed."""
    placed = [kind for kinds in QUEUE_KINDS.values() for kind in kinds]
    assert sorted(placed) == sorted(JobKind)
    assert {queue_for(kind) for kind in JobKind} == set(QUEUE_KINDS) == {"cpu", "gpu", "engine"}


def test_steps_run_diarization_before_the_steps_that_read_it() -> None:
    order = list(STEP_ORDER)
    assert order.index("diarization") < order.index("emotion")
    assert order.index("diarization") < order.index("transcription")
    assert set(STEP_KINDS) == set(STEP_ORDER)


def test_retry_params_round_trip_and_unknown_keys_are_refused() -> None:
    stored = validate(JobKind.enhance, {"strength": 0.5, "normalize_lufs": -16})
    assert validate(JobKind.enhance, stored) == stored
    with pytest.raises(ValueError):
        validate(JobKind.enhance, {"strength": 0.5, "auto_triggered": True})


def test_enqueue_refuses_parent_kinds() -> None:
    job = Job(kind=JobKind.analyze)
    with pytest.raises(ValueError, match="no task"):
        flow.enqueue(cast(Session, None), job)


def test_a_kind_on_the_engines_queue_can_wait_and_no_other_is_there() -> None:
    """A job put back in the queue stores `first_try_at`; one whose params refuse it stays `running`."""
    on_queue = {kind for kind in RUNNABLE if queue_for(kind) == "engine"}
    can_wait = {k for k, model in JOB_PARAMS.items() if "first_try_at" in model.model_fields}
    assert on_queue == can_wait == ENGINE_KINDS and JobKind.understand in on_queue
