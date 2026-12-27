"""What a job does around its answer, without a database: the engine keeps a result until it is stored, and
the loudness that follows waits for its turn."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID

import grpc
import pytest

from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_result import slot_end
from app.engine.client import EngineClient
from app.jobs.params import UnderstandParams
from app.workers.context import JobContext, JobFailed
from app.workers.handlers import loudness, understand
from app.workers.handlers.understand import _Answer
from app.workers.handlers.understand_write import Outcome, describe
from tests.engine.analysis_samples import report
from tests.engine.fake_engine import FakeEngine, refuse

JOB = UUID("11111111-1111-4111-8111-111111111111")
RECORDING = SimpleNamespace(id=1, public_id=JOB, file_key=lambda: "recordings/r/original.mp3")


class Context:
    public_id = JOB
    settings = SimpleNamespace(has_engine=True)
    params = UnderstandParams(steps=["events"]).model_dump(mode="json")
    summary = ""

    def __init__(self) -> None:
        self.result: dict[str, Any] = {}
        self.ticks = 0
        self.on_tick: Callable[[], None] = lambda: None

    def progress(self, _fraction: float, *, force: bool = False) -> None:
        self.ticks += 1
        self.on_tick()

    def require_recording(self) -> Any:
        return RECORDING

    def session(self) -> Any:
        from contextlib import nullcontext

        return nullcontext()

    def lock_running(self, _db: Any) -> None:
        return None


@pytest.fixture
def ctx() -> Context:
    return Context()


# --- a result the engine holds -----------------------------------------------------------------------


@pytest.fixture
def did(monkeypatch: pytest.MonkeyPatch, client: EngineClient) -> list[str]:
    """The order of what `run_understand` does; the steps themselves are tested elsewhere."""
    order: list[str] = []
    monkeypatch.setattr(understand, "speech_turns", lambda _ctx: ([], True))
    monkeypatch.setattr(understand, "stored_before", lambda _ctx: False)
    monkeypatch.setattr(understand, "get_client", lambda: client)
    monkeypatch.setattr(understand, "_ask", lambda *_: _Answer([], held=True))
    monkeypatch.setattr(understand, "_store", lambda *_: order.append("stored"))
    monkeypatch.setattr(understand, "_finish", lambda _ctx: order.append("finished"))
    monkeypatch.setattr(understand, "collect_result", lambda job: order.append(f"collected {job}"))
    return order


def test_a_result_is_collected_once_it_is_stored(ctx: Context, did: list[str]) -> None:
    understand.run_understand(cast(JobContext, ctx))
    assert did == ["stored", f"collected {JOB}", "finished"]


def test_a_result_that_was_not_stored_stays_held(
    ctx: Context, did: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails(*_: Any) -> None:
        raise JobFailed("the disk is full")

    monkeypatch.setattr(understand, "_store", fails)
    with pytest.raises(JobFailed):
        understand.run_understand(cast(JobContext, ctx))
    assert did == []


def test_a_worker_that_died_after_storing_left_the_hold_to_the_next(
    ctx: Context, did: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(understand, "stored_before", lambda _ctx: True)
    understand.run_understand(cast(JobContext, ctx))
    assert did == [f"collected {JOB}", "finished"]


def test_an_answer_the_engine_never_gave_is_not_collected(
    ctx: Context, did: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(understand, "_ask", lambda *_: _Answer([]))
    understand.run_understand(cast(JobContext, ctx))
    assert did == ["stored", "finished"]


# --- a step that ends without a result ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("state", "reason", "says"),
    [
        ("SKIPPED", "does_not_fit", "its model does not fit on the card"),
        ("FAILED", "load_failed", "its model could not be loaded"),
        ("SKIPPED", "from_the_future", "the engine says from_the_future"),
    ],
)
def test_the_reason_of_a_step_is_on_the_page(state: str, reason: str, says: str) -> None:
    end = slot_end(report("events", state, reason))
    summary, result = describe([Outcome("events", end)], [], [])
    assert summary == f"No events result: {says}."
    assert result["steps"]["events"]["reason"] == reason


# --- the loudness that follows -----------------------------------------------------------------------


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The loudness that was stored. Waiting takes no time: `clock` is what passes."""
    kept: list[float] = []
    now = [0.0]
    monkeypatch.setattr(loudness.repo, "is_known", lambda *_: False)
    monkeypatch.setattr(
        loudness.repo, "add", lambda *_, integrated_lufs, **__: kept.append(integrated_lufs)
    )
    monkeypatch.setattr(loudness.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(loudness.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return kept


def _full(times: int) -> Callable[[Any, grpc.ServicerContext], pb.LoudnessResponse]:
    """An engine with no place for background work, `times` times."""
    left: Iterator[int] = iter(range(times))

    def answer(_request: Any, context: grpc.ServicerContext) -> pb.LoudnessResponse:
        if next(left, None) is not None:
            refuse(context, grpc.StatusCode.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=5)
        return pb.LoudnessResponse(integrated_lufs=-23)

    return answer


def _asked(engine: FakeEngine) -> int:
    return sum(isinstance(r, pb.LoudnessRequest) for r in engine.requests)


def test_the_loudness_comes_back_when_the_engine_has_no_place(
    ctx: Context, engine: FakeEngine, client: EngineClient, stored: list[float]
) -> None:
    engine.on("Loudness", _full(2))
    loudness.measure_loudness(cast(JobContext, ctx), client)
    assert (stored, _asked(engine)) == ([-23.0], 3)
    assert ctx.ticks >= 10, "a cancel is seen in every second of the wait"


def test_the_wait_for_the_loudness_has_an_end(
    ctx: Context, engine: FakeEngine, client: EngineClient, stored: list[float]
) -> None:
    engine.on("Loudness", _full(10_000))
    loudness.measure_loudness(cast(JobContext, ctx), client)
    assert stored == [] and 1 < _asked(engine) <= loudness.BUSY_FOR_S / 5 + 1


def test_a_refused_loudness_is_not_asked_for_again(
    ctx: Context, engine: FakeEngine, client: EngineClient, stored: list[float]
) -> None:
    engine.on(
        "Loudness",
        lambda _r, context: refuse(
            context, grpc.StatusCode.INVALID_ARGUMENT, "SOURCE_MISSING", retry_after_s=5
        ),
    )
    loudness.measure_loudness(cast(JobContext, ctx), client)
    assert stored == [] and _asked(engine) == 1
