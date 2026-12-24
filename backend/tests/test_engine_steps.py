"""Which steps go to the audio engine, and the child jobs an analysis becomes."""

from __future__ import annotations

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
from app.jobs.params import ENGINE_STEPS, STEP_ORDER
from app.schemas.recordings import AnalyzeOptions, EngineStep
from app.schemas.system import AnalysisSettings
from app.services import analysis_defaults, engine_steps, tool, work
from app.workers.context import JobContext
from app.workers.handlers import ingest, understand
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


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeEngine]:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    engine = FakeEngine()
    monkeypatch.setattr(get_settings(), "engine_url", "http://engine:1")
    with serving(engine) as target:
        client = EngineClient(target, secret)
        monkeypatch.setattr(engine_steps, "get_client", lambda: client)
        yield engine
        client.close()


def test_what_is_offered_is_what_the_engine_says(asked: FakeEngine) -> None:
    asked.features = ["jobs.analysis.affect", "jobs.analysis.noise", "jobs.analysis.quality"]
    assert engine_steps.offered() == {"emotion", "noise"}


def test_an_engine_that_does_not_answer_gets_nothing(asked: FakeEngine) -> None:
    asked.major = 2  # another contract: the client refuses it
    assert engine_steps.offered() == frozenset()


def test_without_an_engine_none_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    def never() -> EngineClient:
        raise AssertionError("no engine is set up")

    monkeypatch.setattr(get_settings(), "engine_url", "")
    monkeypatch.setattr(engine_steps, "get_client", never)
    assert engine_steps.offered() == frozenset()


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
    """Listed from the contract by hand; `busy` and `internal` say no more than their code."""
    known = "deadline does_not_fit no_room paused live_open not_in_stack not_installed not_offered"
    known += " licence load_failed no_turns needs_original hits_truncated result_too_large"
    assert set(understand._WHY) == set(known.split())
