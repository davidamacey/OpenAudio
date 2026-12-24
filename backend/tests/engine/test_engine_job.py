"""What a job does next after each failure of the engine, over a real channel."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import grpc
import pytest

from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.workers import engine_job, tasks
from app.workers.context import JobBusy, JobFailed
from app.workers.engine_job import BROKEN_WAIT_S, cancel_jobs, engine_client
from tests.engine.fake_engine import FakeEngine, refuse, serving

Code = grpc.StatusCode


def submit(client: EngineClient) -> None:
    with engine_client(lambda: client) as engine:
        request = pb.SubmitRequest(job_id="job", analysis=pb.AnalysisOptions(events="auto"))
        engine.run_job(request, on_tick=lambda: None, timeout_s=20)


def refusing(*args: Any, **kwargs: Any) -> Any:
    return lambda _request, context: refuse(context, *args, **kwargs)


def breaking(*args: Any) -> Any:
    def script(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        yield pb.JobEvent(progress=pb.Progress(fraction=0.5))
        refuse(context, *args)

    return script


@pytest.mark.parametrize(
    ("answer", "waits", "counted"),
    [
        (refusing(Code.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=7), 7.0, False),
        (refusing(Code.UNAVAILABLE), BROKEN_WAIT_S, False),
        (refusing(Code.UNAVAILABLE, "GPU_FAULT"), BROKEN_WAIT_S, False),
        (breaking(Code.UNAVAILABLE), BROKEN_WAIT_S, True),
        # "A bug: counted against the task's retry budget" (ErrorCode of the contract).
        (refusing(Code.INTERNAL), BROKEN_WAIT_S, True),
    ],
)
def test_a_job_waits_and_only_a_break_at_its_work_counts(
    engine: FakeEngine, client: EngineClient, answer: Any, waits: float, counted: bool
) -> None:
    engine.on("Submit", answer)
    with pytest.raises(JobBusy) as caught:
        submit(client)
    assert (caught.value.retry_after_s, caught.value.counted) == (waits, counted)


def test_an_engine_that_is_not_there_is_waited_for(secret_file: Path, engine: FakeEngine) -> None:
    with serving(engine) as target:
        pass
    client = EngineClient(target, secret_file)
    with pytest.raises(JobBusy, match="cannot be reached") as caught, engine_client(lambda: client):
        client.capacity()
    assert not caught.value.counted
    client.close()


@pytest.mark.parametrize(
    "answer",
    [
        refusing(Code.INVALID_ARGUMENT, "MEDIA_UNREADABLE"),
        lambda *_: iter([pb.JobEvent(error=pb.JobError(code=pb.ERROR_CODE_INTERNAL))]),
    ],
    ids=["refused", "failed for good"],
)
def test_what_would_be_answered_again_fails_at_once(
    engine: FakeEngine, client: EngineClient, answer: Any
) -> None:
    engine.on("Submit", answer)
    with pytest.raises(JobFailed):
        submit(client)


def test_a_retryable_error_runs_the_job_anew(engine: FakeEngine, client: EngineClient) -> None:
    late = pb.JobError(code=pb.ERROR_CODE_DEADLINE_EXCEEDED, retryable=True)
    engine.on("Submit", lambda *_: iter([pb.JobEvent(error=late)]))
    with pytest.raises(JobBusy) as caught:
        submit(client)
    assert caught.value.counted
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=pb.JobResult())]))
    submit(client)
    assert engine.jobs["job"].end == pb.JobEvent(result=pb.JobResult())


def test_jobs_nobody_waits_for_are_cancelled(
    engine: FakeEngine, client: EngineClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_job, "get_client", lambda: client)
    engine.on("Submit", lambda *_: iter([]))
    with pytest.raises(JobBusy):
        submit(client)
    tasks.cancel_engine_jobs.run(["job", "never there"])
    assert engine.cancelled_jobs == ["job", "never there"]
    assert engine.jobs["job"].end == pb.JobEvent(cancelled=pb.Cancelled())


def test_a_cancel_the_engine_did_not_hear_is_sent_again(
    secret_file: Path, engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    with serving(engine) as target:
        pass
    gone = EngineClient(target, secret_file)
    monkeypatch.setattr(engine_job, "get_client", lambda: gone)
    assert cancel_jobs(["a", "b"]) == ["a", "b"]
    gone.close()
