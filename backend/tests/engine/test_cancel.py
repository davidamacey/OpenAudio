"""Leaving a stream: the engine hears of it, no thread stays behind, and a job is cancelled by its id."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator

import pytest

from app.engine._gen import engine_pb2 as pb
from app.engine.cancel import _AHEAD, follow
from app.engine.client import EngineClient
from app.engine.errors import EngineBroken
from app.engine.leave import KeepsRunning
from tests.engine.fake_engine import FakeEngine

WAIT_S = 20


class Cancelled(Exception):
    """What `ctx.progress()` raises, by another name."""


def cancel_after(ticks: int) -> tuple[Callable[[], None], list[int]]:
    seen: list[int] = []

    def on_tick() -> None:
        seen.append(len(seen))
        if len(seen) > ticks:
            raise Cancelled

    return on_tick, seen


def readers() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "engine-stream"]


def silent(engine: FakeEngine) -> Callable[..., Iterator[pb.JobEvent]]:
    """A job that is accepted and then says nothing until its stream has ended."""

    def script(_request, _context):
        yield pb.JobEvent(accepted=pb.Accepted())
        engine.stream_ended.wait(WAIT_S)

    return script


def test_cancel_reaches_the_server_within_two_ticks(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.on("Submit", silent(engine))
    accepted = threading.Event()
    after: list[int] = []

    def on_tick() -> None:
        if accepted.is_set():
            after.append(1)
            if len(after) == 2:
                raise Cancelled

    with pytest.raises(Cancelled):
        client.run_job(
            pb.SubmitRequest(job_id="job-1"),
            on_tick=on_tick,
            on_event=lambda _event: accepted.set(),
            timeout_s=WAIT_S * 2,
        )
    assert engine.stream_ended.wait(WAIT_S / 2)
    assert engine.cancelled_jobs == ["job-1"]
    assert readers() == []


def test_a_caller_that_is_not_the_one_to_end_the_job_leaves_it_at_work(
    engine: FakeEngine, client: EngineClient
) -> None:
    """Another handler may be waiting for it: a cancel would answer that one, and every later try."""
    engine.on("Submit", silent(engine))

    def lost(_event: pb.JobEvent) -> None:
        raise KeepsRunning

    request = pb.SubmitRequest(job_id="job-3")
    with pytest.raises(KeepsRunning):
        client.run_job(request, on_tick=lambda: None, on_event=lost, timeout_s=WAIT_S)
    assert engine.stream_ended.wait(WAIT_S / 2)
    assert engine.cancelled_jobs == [] and engine.jobs["job-3"].end is None
    engine.finish("job-3", pb.JobEvent(result=pb.JobResult()))
    assert client.run_job(request, on_tick=lambda: None, timeout_s=WAIT_S) == pb.JobResult()
    assert readers() == []


def test_leaving_a_flood_ends_the_call(engine: FakeEngine, client: EngineClient) -> None:
    def flood(_request, context):
        while context.is_active():
            yield pb.SeparateResponse(part=pb.AUDIO_PART_TARGET, data=b"x" * 1024)

    engine.on("Separate", flood)
    with (
        pytest.raises(Cancelled),
        client.separate(
            pb.SeparateRequest(prompt="a dog"), on_tick=lambda: None, timeout_s=WAIT_S
        ) as messages,
    ):
        next(messages)
        raise Cancelled  # nobody reads the rest
    assert engine.stream_ended.wait(WAIT_S / 2)
    assert readers() == []


def test_a_full_queue_does_not_hang_the_reader() -> None:
    class Flood:
        def __init__(self) -> None:
            self.cancelled = False
            self.full = threading.Event()

        def __iter__(self) -> Iterator[int]:
            n = 0
            while not self.cancelled:
                n += 1
                if n == _AHEAD + 2:  # one was read and the queue holds the rest: this one waits
                    self.full.set()
                yield n

        def cancel(self) -> None:
            self.cancelled = True

    flood = Flood()
    messages = follow(flood, lambda: None, 0.01)
    assert next(messages) == 1
    assert flood.full.wait(WAIT_S)
    messages.close()
    assert readers() == []


def test_a_handler_that_fails_on_an_event_cancels_the_job(
    engine: FakeEngine, client: EngineClient
) -> None:
    engine.on("Submit", silent(engine))

    def on_event(_event: pb.JobEvent) -> None:
        raise ValueError("no such row")

    with pytest.raises(ValueError, match="no such row"):
        client.run_job(
            pb.SubmitRequest(job_id="job-2"),
            on_tick=lambda: None,
            on_event=on_event,
            timeout_s=WAIT_S,
        )
    assert engine.cancelled_jobs == ["job-2"]


def test_messages_come_in_order(engine: FakeEngine, client: EngineClient) -> None:
    sent = [pb.SeparateResponse(data=bytes([n])) for n in range(200)]
    engine.on("Separate", lambda _request, _context: iter(sent))
    with client.separate(
        pb.SeparateRequest(prompt="a dog"), on_tick=lambda: None, timeout_s=WAIT_S
    ) as messages:
        assert [m.data for m in messages] == [m.data for m in sent]
    assert readers() == []


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_a_reader_that_dies_is_an_error_and_not_the_end() -> None:
    class Dies:
        def __iter__(self) -> Iterator[int]:
            yield 1
            raise SystemExit  # stands for any error that is not gRPC's own

        def cancel(self) -> None: ...

    on_tick, _ = cancel_after(1000)
    messages = follow(Dies(), on_tick, 0.01)
    assert next(messages) == 1
    with pytest.raises(EngineBroken, match="reading"):
        next(messages)
