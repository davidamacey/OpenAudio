"""What a job does next after each failure of the engine, over a real channel."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import grpc
import pytest

from app.db.enums import JobKind, JobStatus
from app.db.models import Job
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.services import views
from app.workers import engine_job, tasks
from app.workers.context import JobBusy, JobFailed
from app.workers.engine_job import (
    BROKEN_WAIT_S,
    UNREACHABLE_FOR,
    EngineUnreachable,
    EngineWait,
    cancel_jobs,
    engine_client,
)
from tests.engine.fake_engine import FakeEngine, job_error, refuse, serving

Code = grpc.StatusCode


class FakeContext:
    """The parts of a `JobContext` a wait is written through."""

    def __init__(self) -> None:
        params = {"steps": ["events"], "options": {}}
        self.job = Job(kind=JobKind.understand, params=params, status=JobStatus.running)

    @contextmanager
    def session(self) -> Iterator[None]:
        yield

    def lock_running(self, _db: Any) -> Job:
        return self.job


@pytest.fixture
def ctx() -> Any:
    return FakeContext()


@pytest.fixture
def gone(secret_file: Path, engine: FakeEngine) -> Iterator[EngineClient]:
    """A client of an engine that is not there any more."""
    with serving(engine) as target:
        pass
    client = EngineClient(target, secret_file)
    yield client
    client.close()


def submit(client: EngineClient, ctx: Any = None) -> None:
    with engine_client(ctx or cast(Any, FakeContext()), lambda: client) as engine:
        request = pb.SubmitRequest(job_id="job", analysis=pb.AnalysisOptions(events="auto"))
        engine.run_job(request, on_tick=lambda: None, timeout_s=20)


def refusing(*args: Any, **kwargs: Any) -> Any:
    return lambda _request, context: refuse(context, *args, **kwargs)


def breaking(*args: Any) -> Any:
    def script(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        yield pb.JobEvent(progress=pb.Progress(fraction=0.5))
        refuse(context, *args)

    return script


def failing(*args: Any, **kwargs: Any) -> Any:
    """A job that ends with this error."""
    return lambda *_: iter([pb.JobEvent(error=job_error(*args, **kwargs))])


@pytest.mark.parametrize(
    ("answer", "waits", "counted"),
    [
        (refusing(Code.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=7), 7.0, False),
        (refusing(Code.UNAVAILABLE), BROKEN_WAIT_S, False),
        (breaking(Code.UNAVAILABLE), BROKEN_WAIT_S, True),
        (refusing(Code.RESOURCE_EXHAUSTED, "RESULTS_UNCOLLECTED", retry_after_s=3), 3.0, False),
        # The engine is there and says that this try counts, also before it took the job.
        (refusing(Code.UNAVAILABLE, "GPU_FAULT"), BROKEN_WAIT_S, True),
        (refusing(Code.UNAVAILABLE, "UNAVAILABLE"), BROKEN_WAIT_S, True),
        (refusing(Code.DEADLINE_EXCEEDED, "DEADLINE_OVER"), BROKEN_WAIT_S, True),
        # The room is taken now: come back. Memory refused to work that had its room: a lost try.
        (failing("RESOURCE_EXHAUSTED", "DEVICE_BYTES", after_ms=4000), 4.0, False),
        (failing("RESOURCE_EXHAUSTED", "DEVICE_MEMORY_REFUSED", after_ms=1000), 60.0, True),
        # Of a newer engine: never a wait, which counts nothing.
        (failing("RESOURCE_EXHAUSTED", "UNKNOWN", action="WAIT", after_ms=1000), 60.0, True),
        (failing("RESOURCE_EXHAUSTED", "QUEUE_FULL", action="UNKNOWN"), 60.0, True),
        (refusing(Code.UNAVAILABLE, "NOT_READY", action="ASK_SOMEONE"), 60.0, True),
        # Not the engine's: the transport gives a status alone.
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


def test_an_engine_that_is_not_there_is_waited_for(gone: EngineClient, ctx: Any) -> None:
    with (
        pytest.raises(JobBusy, match="cannot be reached") as caught,
        engine_client(ctx, lambda: gone),
    ):
        gone.capacity()
    assert not caught.value.counted
    assert "cannot be reached" in ctx.job.params["waiting_for"]
    assert ctx.job.params["unreachable_since"] is not None


START = datetime(2026, 1, 1, tzinfo=UTC)


def test_an_engine_that_stays_away_is_given_up_after_minutes(
    gone: EngineClient, ctx: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = [START]
    monkeypatch.setattr(engine_job.flow, "now", lambda: now[0])

    def ask() -> None:
        with engine_client(ctx, lambda: gone):
            gone.capacity()

    with pytest.raises(JobBusy):
        ask()
    now[0] = START + UNREACHABLE_FOR - timedelta(seconds=1)
    with pytest.raises(JobBusy):
        ask()
    now[0] = START + UNREACHABLE_FOR
    with pytest.raises(EngineUnreachable, match=r"Gave up after 15 minutes: .*cannot be reached"):
        ask()


@pytest.mark.parametrize(
    ("reason", "gives_up"), [("QUEUE_FULL", False), ("NOT_READY", True), ("DRAINING", True)]
)
def test_only_an_engine_that_is_not_up_has_the_short_wait(
    engine: FakeEngine,
    client: EngineClient,
    ctx: Any,
    monkeypatch: pytest.MonkeyPatch,
    reason: str,
    gives_up: bool,
) -> None:
    now = [START]
    monkeypatch.setattr(engine_job.flow, "now", lambda: now[0])
    engine.on("Submit", refusing(Code.UNAVAILABLE, reason, retry_after_s=1))
    with pytest.raises(JobBusy):
        submit(client, ctx)
    now[0] = START + timedelta(hours=1)
    with pytest.raises(EngineUnreachable if gives_up else JobBusy):
        submit(client, ctx)


def test_an_engine_that_answered_meanwhile_starts_the_short_wait_anew(
    engine: FakeEngine,
    client: EngineClient,
    gone: EngineClient,
    ctx: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [START]
    monkeypatch.setattr(engine_job.flow, "now", lambda: now[0])
    with pytest.raises(JobBusy):
        submit(gone, ctx)
    engine.on("Submit", refusing(Code.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=1))
    with pytest.raises(JobBusy):
        submit(client, ctx)
    assert ctx.job.params["unreachable_since"] is None
    assert ctx.job.params["waiting_for"].startswith("the engine is busy")
    now[0] = START + timedelta(hours=1)
    with pytest.raises(JobBusy):
        submit(gone, ctx)


@pytest.mark.parametrize(
    "answer",
    [
        refusing(Code.INVALID_ARGUMENT, "MEDIA_UNREADABLE"),
        failing("INTERNAL", "INTERNAL"),
        failing("FAILED_PRECONDITION", "EXCEEDS_VRAM_BUDGET"),
        failing("RESOURCE_EXHAUSTED", "ROOM_WAIT_OVER"),
        failing("UNAVAILABLE", "SOURCE_REFUSED"),
        failing("UNAVAILABLE", "UNKNOWN", action="FINAL"),
    ],
    ids=["refused", "failed for good", "never fits", "has waited", "no other address", "unknown"],
)
def test_what_would_be_answered_again_fails_at_once(
    engine: FakeEngine, client: EngineClient, answer: Any
) -> None:
    engine.on("Submit", answer)
    with pytest.raises(JobFailed):
        submit(client)


def test_a_retryable_error_runs_the_job_anew(engine: FakeEngine, client: EngineClient) -> None:
    engine.on("Submit", failing("DEADLINE_EXCEEDED", "DEADLINE_OVER"))
    with pytest.raises(JobBusy) as caught:
        submit(client)
    assert caught.value.counted
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=pb.JobResult())]))
    submit(client)
    assert engine.jobs["job"].end == pb.JobEvent(result=pb.JobResult())


def test_a_refused_url_ends_the_job_and_a_new_one_runs_it(
    engine: FakeEngine, client: EngineClient
) -> None:
    def ask(url: str) -> None:
        request = pb.SubmitRequest(job_id="job", source=pb.Source(presigned_url=url))
        with engine_client(cast(Any, FakeContext()), lambda: client) as found:
            found.run_job(request, on_tick=lambda: None, timeout_s=20)

    engine.on("Submit", failing("UNAVAILABLE", "SOURCE_REFUSED"))
    with pytest.raises(JobFailed, match="storage refused"):
        ask("https://store/old")
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=pb.JobResult())]))
    ask("https://store/new")
    assert engine.jobs["job"].request.source.presigned_url == "https://store/new"


@pytest.mark.parametrize("method", ["Denoise", "Separate"])
def test_a_card_that_is_full_makes_a_file_wait(
    engine: FakeEngine, client: EngineClient, method: str
) -> None:
    """Noise removal is refused before its stream opens, a separation inside it: the same wait."""

    def full(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.SeparateResponse]:
        if method == "Separate":
            yield pb.SeparateResponse(fraction=0.0)
        refuse(context, Code.RESOURCE_EXHAUSTED, "DEVICE_BYTES", retry_after_s=8)

    engine.on(method, full)
    ctx = cast(Any, FakeContext())
    with pytest.raises(JobBusy) as caught, engine_client(ctx, lambda: client) as found:
        call = (
            found.denoise(pb.DenoiseRequest(), on_tick=lambda: None, timeout_s=20)
            if method == "Denoise"
            else found.separate(pb.SeparateRequest(), on_tick=lambda: None, timeout_s=20)
        )
        with call as messages:
            list(messages)
    assert (caught.value.retry_after_s, caught.value.counted) == (8.0, False)


@pytest.mark.parametrize(
    ("waiting", "says"),
    [
        (pb.ROOM_WAIT_LIVE_SESSION, "a live session has its card"),
        (pb.ROOM_WAIT_OTHER_WORK, "other work has its card"),
        (pb.ROOM_WAIT_PLACE, "other jobs come first"),
        (99, "it has not begun"),
    ],
)
def test_what_a_job_waits_for_in_the_engine_is_kept_with_it(
    ctx: Any, waiting: int, says: str
) -> None:
    wait = EngineWait(ctx)
    wait.at(pb.Progress(waiting=waiting))
    assert ctx.job.params["waiting_for"] == says
    assert ctx.job.params["unreachable_since"] is None
    ctx.job.params = {**ctx.job.params, "waiting_for": "written once"}
    wait.at(
        pb.Progress(waiting=waiting)
    )  # the engine says it again every minute, and on every event
    assert ctx.job.params["waiting_for"] == "written once"
    wait.at(pb.Progress(fraction=0.1))
    assert ctx.job.params["waiting_for"] is None


def test_a_running_job_says_what_it_waits_for() -> None:
    row = Job(kind=JobKind.understand, params={"waiting_for": "x"}, status=JobStatus.running)
    assert views._waiting(row) == "Waiting for the audio engine: x"
    row.status = JobStatus.failed
    assert views._waiting(row) is None


def test_a_stored_result_is_collected_and_a_deaf_engine_costs_nothing(
    engine: FakeEngine,
    client: EngineClient,
    gone: EngineClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=pb.JobResult())]))
    request = pb.SubmitRequest(job_id="job", hold_until_collected=True)
    client.run_job(request, on_tick=lambda: None, timeout_s=20)
    monkeypatch.setattr(engine_job, "get_client", lambda: gone)
    engine_job.collect_result("job")
    assert engine.held_jobs() == ["job"]
    monkeypatch.setattr(engine_job, "get_client", lambda: client)
    engine_job.collect_result("job")
    assert engine.held_jobs() == []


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
    gone: EngineClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_job, "get_client", lambda: gone)
    assert cancel_jobs(["a", "b"]) == ["a", "b"]
