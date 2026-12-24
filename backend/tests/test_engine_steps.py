"""Which steps go to the audio engine, and the child jobs an analysis becomes."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast, get_args

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict
from app.db.enums import RequestedVia
from app.engine.client import EngineClient
from app.engine.errors import EngineBroken
from app.engine.reasons import WHY
from app.jobs.params import ENGINE_STEPS, STEP_ORDER
from app.schemas.recordings import AnalyzeOptions, EngineStep
from app.schemas.system import AnalysisSettings
from app.services import analysis_defaults, engine_steps, tool, work
from app.workers.context import JobContext
from app.workers.handlers import ingest
from tests.engine.fake_engine import SECRET, FakeEngine, serving
from tests.job_fakes import FakeDb, FakeJobs, scope

ALL: frozenset[EngineStep] = frozenset({"events", "emotion", "language", "noise"})


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch) -> AnalysisSettings:
    """The operator's saved settings."""
    settings = AnalysisSettings()
    monkeypatch.setattr(analysis_defaults, "load", lambda _db: settings)
    return settings


@pytest.fixture
def build(monkeypatch: pytest.MonkeyPatch, saved: AnalysisSettings, tmp_path: Path) -> Any:
    fake = FakeJobs().install(monkeypatch)
    # No model of this app's own, whatever this machine has.
    monkeypatch.setattr(get_settings(), "model_store_dir", tmp_path)

    def chain(steps: Any, offered: frozenset[EngineStep] = ALL) -> list[Any]:
        parent = work.build_analyze_chain(
            cast(Session, FakeDb(fake)),
            1,
            steps,
            AnalyzeOptions(event_threshold=0.6),
            via=RequestedVia.ui,
            offered=offered,
        )
        return fake.kids(parent)

    return chain


def kinds(jobs: list[Any]) -> list[str]:
    return [j.kind.value for j in jobs]


def test_the_steps_of_the_engine_are_the_ones_a_setting_may_name() -> None:
    assert set(ENGINE_STEPS) == set(get_args(EngineStep)) == ALL


def test_one_child_for_all_engine_steps(build: Any) -> None:
    kids = build([s for s in STEP_ORDER if s != "vad"])
    assert kinds(kids) == [
        "diarization",
        "understand",
        "transcription",
        "voice",
        "features",
        "quality",
        "embed",
        "fingerprint",
        "caption",
    ]
    assert kids[1].params["steps"] == ["events", "emotion", "language", "noise"]
    assert kids[1].params["options"]["event_threshold"] == 0.6


def test_a_step_the_engine_lacks_stays_a_child_of_its_own(build: Any) -> None:
    kids = build(["diarization", "events", "emotion"], frozenset({"events"}))
    assert kinds(kids) == ["diarization", "understand", "emotion"]
    assert kids[1].params["steps"] == ["events"]
    assert kinds(build(["events"], frozenset())) == ["events"]


def test_a_step_switched_off_is_not_asked_of_the_engine(
    build: Any, saved: AnalysisSettings
) -> None:
    saved.engine_steps_off = ["events"]
    kids = build(["diarization", "events", "emotion"])
    assert kinds(kids) == ["diarization", "understand", "events"]
    assert kids[1].params["steps"] == ["emotion"]


def test_noise_is_measured_beside_speech_that_was_looked_for(build: Any) -> None:
    assert kinds(build(["noise"])) == ["vad", "understand"]


def test_a_step_only_the_engine_does_is_refused_without_it(build: Any) -> None:
    with pytest.raises(Conflict, match="only the audio engine does noise") as refused:
        build(["events", "noise"], frozenset())
    assert refused.value.code == "not_ready"


def test_languages_are_told_first_when_the_engine_can(
    build: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "transcription_provider", "local")
    kids = build(["transcription"], frozenset({"language"}))
    assert kinds(kids) == ["vad", "understand", "transcription"]
    assert kinds(build(["transcription"], frozenset())) == ["transcription"]


def test_a_tool_request_needs_no_model_here_for_what_the_engine_does() -> None:
    settings = get_settings().model_copy(update={"model_store_dir": Path("/nowhere")})
    assert tool._tasks_off_reason(settings, ("events",), {}, frozenset({"events"})) is None
    reason = tool._tasks_off_reason(settings, ("events",), {}, frozenset())
    assert reason == "no model in the store for: events"


def test_a_tool_request_minds_the_steps_switched_off(
    monkeypatch: pytest.MonkeyPatch, saved: AnalysisSettings
) -> None:
    """The engine offers it, the operator keeps it away, and there is no model here."""
    settings = get_settings().model_copy(update={"model_store_dir": Path("/nowhere")})
    monkeypatch.setattr(engine_steps, "offered", lambda: ALL)
    db = cast(Session, None)

    def tag() -> tuple[bool, str | None]:
        [found] = [o for o in tool.operations(db, settings).operations if o.id == "tag"]
        return found.ready, found.reason

    assert tag() == (True, None)
    tool._validate(db, settings, "tag", {}, 0, ALL)
    saved.engine_steps_off = ["events"]
    assert tag() == (False, "no model in the store for: events")
    with pytest.raises(Conflict, match="no model in the store for: events"):
        tool._validate(db, settings, "tag", {}, 0, ALL)


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeEngine]:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    engine = FakeEngine()
    monkeypatch.setattr(get_settings(), "engine_url", "http://engine:1")
    engine_steps.forget()
    with serving(engine) as target:
        client = EngineClient(target, secret)
        monkeypatch.setattr(engine_steps, "get_client", lambda: client)
        yield engine
        client.close()
    engine_steps.forget()


def test_what_is_offered_is_what_the_engine_says(asked: FakeEngine) -> None:
    asked.features = ["jobs.analysis.affect", "jobs.analysis.noise", "jobs.analysis.quality"]
    assert engine_steps.offered() == {"emotion", "noise"}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [100.0]
    monkeypatch.setattr(engine_steps, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return now


def test_an_engine_that_never_answered_gets_all_it_could_do(
    asked: FakeEngine, tmp_path: Path
) -> None:
    """A wrong secret stays wrong: the steps must not run here meanwhile, by another model."""
    (tmp_path / "secret").write_text("another-secret")
    assert engine_steps.offered() == ALL
    assert "does not accept this app's secret" in str(engine_steps.problem())


def test_an_engine_that_stopped_answering_keeps_the_steps_it_offered(
    asked: FakeEngine, clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked.features = ["jobs.analysis.affect"]
    assert engine_steps.offered() == {"emotion"} and engine_steps.problem() is None
    client = engine_steps.get_client()
    client._capacity = None  # its time is over
    asked.major = 2  # another contract: the client refuses it
    assert engine_steps.offered() == {"emotion"}
    assert "contract 2" in str(engine_steps.problem())
    asked.major, asked.features = 1, ["jobs.analysis.events"]
    clock[0] += engine_steps.FAILED_FOR_S
    assert engine_steps.offered() == {"events"} and engine_steps.problem() is None


def test_a_failure_is_not_asked_for_again_at_once(asked: FakeEngine, clock: list[float]) -> None:
    """Each question may wait 5 s for an engine that says nothing."""
    asked.major = 2
    for _ in range(4):
        engine_steps.offered()
        engine_steps.problem()
    assert asked.capacity_calls == 1
    clock[0] += 9.9
    engine_steps.offered()
    assert asked.capacity_calls == 1
    clock[0] += 0.1
    engine_steps.offered()
    assert asked.capacity_calls == 2


def test_one_request_waits_for_the_engine_and_the_others_do_not(
    asked: FakeEngine, clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked.features = ["jobs.analysis.affect"]
    engine_steps.offered()
    waiting, go = threading.Event(), threading.Event()

    def slow() -> EngineClient:
        waiting.set()
        assert go.wait(20)
        raise EngineBroken("gone")

    monkeypatch.setattr(engine_steps, "get_client", slow)
    first = threading.Thread(target=engine_steps.offered)
    first.start()
    try:
        assert waiting.wait(20)
        waiting.clear()
        assert engine_steps.offered() == {"emotion"}, "the last answer, without a wait"
        assert not waiting.is_set()
    finally:
        go.set()
        first.join(20)
    assert engine_steps.problem() == "gone"


def test_without_an_engine_none_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    def never() -> EngineClient:
        raise AssertionError("no engine is set up")

    monkeypatch.setattr(get_settings(), "engine_url", "")
    monkeypatch.setattr(engine_steps, "get_client", never)
    assert engine_steps.offered() == frozenset() and engine_steps.problem() is None


def test_an_upload_leaves_out_what_only_the_engine_does_when_there_is_none(
    monkeypatch: pytest.MonkeyPatch, saved: AnalysisSettings
) -> None:
    """Refusing the saved steps here would fail the import, and with it the recording."""
    fake = FakeJobs().install(monkeypatch)
    ctx = cast(JobContext, SimpleNamespace(session=lambda: scope(FakeDb(fake))))
    monkeypatch.setattr(engine_steps, "offered", lambda: engine_steps.NONE)
    saved.steps = ["vad", "noise"]
    ingest._queue_analysis(ctx, 1)
    assert kinds(list(fake.rows.values())) == ["analyze", "vad"]
    fake.rows.clear()
    monkeypatch.setattr(engine_steps, "offered", lambda: ALL)
    ingest._queue_analysis(ctx, 1)
    assert kinds(list(fake.rows.values())) == ["analyze", "vad", "understand"]


def test_every_reason_of_the_contract_has_words_for_the_user() -> None:
    """Listed from the contract by hand; `busy` and `internal` say no more than their code. The last two
    are this app's own."""
    known = "deadline does_not_fit no_room paused live_open not_in_stack not_installed not_offered"
    known += " licence load_failed no_turns needs_original hits_truncated result_too_large"
    known += " malformed_result no_report"
    assert set(WHY) == set(known.split())
