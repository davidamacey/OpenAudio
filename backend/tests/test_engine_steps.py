"""Which steps go to the audio engine, and the child jobs an analysis becomes."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast, get_args

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind, JobStatus, RequestedVia
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.engine.errors import EngineBroken
from app.engine.reasons import WHY
from app.jobs.params import ENGINE_STEPS, STEP_ORDER
from app.schemas.recordings import AnalyzeOptions, EngineStep
from app.schemas.system import AnalysisSettings
from app.services import analysis_defaults, engine_steps, jobs, tool, work
from app.workers.context import JobContext, JobFailed
from app.workers.handlers import ingest
from app.workers.tasks import load_handler
from tests.engine.fake_engine import SECRET, FakeEngine, off, serving
from tests.job_fakes import FakeDb, FakeJobs, scope

ENGINE = "http://ot-engine:8711"
ALL: frozenset[EngineStep] = frozenset(
    {
        "diarization",
        "transcription",
        "events",
        "emotion",
        "language",
        "voice",
        "noise",
        "sound_quality",
    }
)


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

    def unasked() -> EngineClient:
        raise AssertionError("a plan does not depend on what the engine answers now")

    monkeypatch.setattr(engine_steps, "get_client", unasked)

    def chain(steps: Any, engine: str = ENGINE) -> list[Any]:
        monkeypatch.setattr(get_settings(), "engine_url", engine)
        parent = work.build_analyze_chain(
            cast(Session, FakeDb(fake)),
            1,
            steps,
            AnalyzeOptions(event_threshold=0.6),
            via=RequestedVia.ui,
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
        "understand",
        "features",
        "quality",
        "embed",
        "fingerprint",
        "caption",
    ]
    assert kids[0].params["steps"] == [
        "diarization",
        "transcription",
        "events",
        "emotion",
        "language",
        "voice",
        "noise",
        "sound_quality",
    ]
    assert kids[0].params["options"]["event_threshold"] == 0.6


def test_no_model_here_does_a_step_of_the_engine(build: Any, saved: AnalysisSettings) -> None:
    """Whatever it lacks or the operator keeps off: its job says so."""
    saved.engine_steps_off = ["events"]
    kids = build(["diarization", "events", "emotion", "language"])
    assert kinds(kids) == ["understand"]
    assert kids[0].params["steps"] == ["diarization", "events", "emotion", "language"]


def test_with_no_engine_set_up_the_steps_run_here(build: Any) -> None:
    assert kinds(build(["diarization", "events"], "")) == ["diarization", "events"]


def test_noise_is_measured_beside_speech_that_was_looked_for(build: Any) -> None:
    assert kinds(build(["noise"])) == ["vad", "understand"]


def test_the_quality_of_the_sound_needs_no_speech_and_no_default(build: Any) -> None:
    assert kinds(build(["sound_quality"])) == ["understand"]
    assert "sound_quality" not in AnalysisSettings().steps, (
        "it is asked for, or chosen in the settings"
    )


@pytest.mark.parametrize("step", ["noise", "voice", "sound_quality"])
def test_a_step_only_the_engine_does_is_refused_without_it(build: Any, step: str) -> None:
    with pytest.raises(Conflict, match=f"only the audio engine does {step}") as refused:
        build(["events", step], "")
    assert refused.value.code == "not_ready"


def test_languages_are_told_with_a_transcript_when_the_engine_can(
    build: Any, saved: AnalysisSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In the same job: the engine knows where speech is from its own transcript."""

    def steps() -> list[str]:
        [kid] = build(["transcription"])
        assert kid.kind == JobKind.understand
        return kid.params["steps"]

    assert steps() == ["transcription", "language"]
    assert kinds(build(["transcription"], "")) == ["transcription"]
    saved.engine_steps_off = ["language"]
    assert steps() == ["transcription"], "asked for by nobody"
    saved.engine_steps_off = []
    monkeypatch.setattr(get_settings(), "gpu_choice", "none")
    assert steps() == ["transcription"], "nothing here can tell"


def test_a_step_here_still_needs_stored_speech(build: Any, saved: AnalysisSettings) -> None:
    """The transcript of the engine stores no speech regions, and `quality` runs in another job."""
    saved.engine_steps_off = ["language"]
    kids = build(["transcription", "quality"])
    assert kinds(kids) == ["vad", "understand", "quality"]
    assert kinds(build(["diarization", "quality"])) == ["understand", "quality"]


def test_voices_are_measured_in_the_job_that_finds_the_speakers(build: Any) -> None:
    [kid] = build(["voice", "diarization"])
    assert kid.params["steps"] == ["diarization", "voice"]
    assert kinds(build(["voice"])) == ["vad", "understand"]


def test_a_tool_request_for_voices_needs_the_engine(
    monkeypatch: pytest.MonkeyPatch, saved: AnalysisSettings
) -> None:
    """Praat is still in the image, for a selection; it does not make this one ready."""
    monkeypatch.setattr(get_settings(), "engine_url", "")
    found = tool._engine_tasks(cast(Session, None), tool._engine_off())
    assert found == dict.fromkeys(
        ("voice", "noise", "sound_quality", "enhance", "separation"), "not_deployed"
    )
    reason = tool._tasks_off_reason(get_settings(), ("voice",), {}, found)
    assert reason == "no voice: the audio engine is not deployed on this install"


def test_a_tool_request_needs_no_model_here_for_what_the_engine_does() -> None:
    settings = get_settings().model_copy(update={"model_store_dir": Path("/nowhere")})
    assert tool._tasks_off_reason(settings, ("events",), {}, {"events": None}) is None
    reason = tool._tasks_off_reason(settings, ("events",), {}, {})
    assert reason == "no model in the store for: events"


def test_a_tool_request_is_told_why_the_engine_would_skip_it(
    monkeypatch: pytest.MonkeyPatch, saved: AnalysisSettings, asked: FakeEngine
) -> None:
    """The store of this app is never the answer."""
    settings = get_settings().model_copy(update={"model_store_dir": Path("/nowhere")})
    db = cast(Session, None)

    def tag() -> str | None:
        engine_steps.forget()
        engine_steps.get_client()._capacity = None
        [found] = [o for o in tool.operations(db, settings).operations if o.id == "tag"]
        assert found.ready == (found.reason is None)
        return found.reason

    assert tag() is None
    asked.features, asked.capabilities = [], [off("events", "not_installed", "ced-base")]
    assert tag() == "no events: its model is not installed on the engine"
    with pytest.raises(Conflict, match="not installed on the engine"):
        tool._validate(db, settings, "tag", {}, 0, engine_steps.why_off())
    saved.engine_steps_off = ["events"]
    assert tag() == "no events: it is switched off in the settings"
    saved.engine_steps_off = []
    monkeypatch.setattr(get_settings(), "gpu_choice", "none")
    assert tag() == "no events: the audio engine is not deployed on this install"


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeEngine]:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    engine = FakeEngine()
    monkeypatch.setattr(get_settings(), "engine_url", "http://engine:1")
    engine_steps.forget()
    with serving(engine) as target:
        client = EngineClient(target, secret)
        for connect in ("get_client", "get_sound_client"):
            monkeypatch.setattr(engine_steps, connect, lambda: client)
        yield engine
        client.close()
    engine_steps.forget()


def reasons() -> dict[str, str]:
    return {step: why.reason for step, why in engine_steps.why_off().items()}


def test_what_is_off_has_the_engines_reason(asked: FakeEngine) -> None:
    asked.features = ["jobs.analysis.affect", "jobs.analysis.language", "jobs.asr"]
    asked.capabilities = [
        off("events", "not_installed", "ced-base"),
        off("emotion", "paused"),
        off("speakers", "does_not_fit", "diar"),
        pb.CapabilityStatus(name="spoken_language", state="on"),
        pb.CapabilityStatus(name="noise_level", state="on after restart"),
        off("delivery", "paused"),
        off("quality", "licence", "audiobox-aesthetics"),
    ]
    assert reasons() == {
        "diarization": "does_not_fit",
        "events": "not_installed",
        "emotion": "paused",
        "noise": "after_restart",
        "voice": "paused",
        "sound_quality": "licence",
    }


def test_an_engine_that_lists_no_capabilities_does_not_offer_what_it_has_no_feature_for(
    asked: FakeEngine,
) -> None:
    asked.features = ["jobs.analysis.affect", "jobs.analysis.noise", "jobs.diarize"]
    lacking = ("transcription", "events", "language", "voice", "sound_quality")
    assert reasons() == dict.fromkeys(lacking, "not_offered")


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    now = [100.0]
    monkeypatch.setattr(engine_steps, "time", SimpleNamespace(monotonic=lambda: now[0]))
    return now


def test_an_engine_that_does_not_answer_is_unknown_and_not_replaced(
    asked: FakeEngine, tmp_path: Path
) -> None:
    """A wrong secret stays wrong: the steps are still the engine's, and nothing is said of them."""
    (tmp_path / "secret").write_text("another-secret")
    assert engine_steps.on_engine() == ALL and engine_steps.why_off() == {}
    assert "does not accept this app's secret" in str(engine_steps.problem())


def test_an_old_answer_is_no_answer(asked: FakeEngine, clock: list[float]) -> None:
    asked.features = ["jobs.analysis.affect"]
    assert "events" in reasons() and engine_steps.problem() is None
    client = engine_steps.get_client()
    client._capacity = None  # its time is over
    asked.major = 2  # another contract: the client refuses it
    assert reasons() == {} and engine_steps.on_engine() == ALL
    assert "contract 2" in str(engine_steps.problem())
    asked.major = 1
    clock[0] += engine_steps.FAILED_FOR_S
    assert "events" in reasons() and engine_steps.problem() is None


def test_a_failure_is_not_asked_for_again_at_once(asked: FakeEngine, clock: list[float]) -> None:
    """Each question may wait 5 s for an engine that says nothing."""
    asked.major = 2
    for _ in range(4):
        engine_steps.why_off()
        engine_steps.problem()
    assert asked.capacity_calls == 1
    clock[0] += 9.9
    engine_steps.why_off()
    assert asked.capacity_calls == 1
    clock[0] += 0.1
    engine_steps.why_off()
    assert asked.capacity_calls == 2


def test_one_request_waits_for_the_engine_and_the_others_do_not(
    asked: FakeEngine, clock: list[float], monkeypatch: pytest.MonkeyPatch
) -> None:
    asked.features = ["jobs.analysis.affect"]
    engine_steps.why_off()
    waiting, go = threading.Event(), threading.Event()

    def slow() -> EngineClient:
        waiting.set()
        assert go.wait(20)
        raise EngineBroken("gone")

    monkeypatch.setattr(engine_steps, "get_client", slow)
    first = threading.Thread(target=engine_steps.why_off)
    first.start()
    try:
        assert waiting.wait(20)
        waiting.clear()
        assert "events" in reasons(), "the last answer, without a wait"
        assert not waiting.is_set()
    finally:
        go.set()
        first.join(20)
    assert engine_steps.problem() == "gone"


@pytest.mark.parametrize(
    ("card", "there"), [("none", False), ("1", True), ("GPU-3f2a", True), ("", True)]
)
def test_whether_there_is_an_engine_is_known_and_not_guessed(
    monkeypatch: pytest.MonkeyPatch, card: str, there: bool
) -> None:
    monkeypatch.setenv("GPU_DEVICE_ID", card)
    assert Settings().has_engine is there


def test_without_an_engine_none_is_asked(monkeypatch: pytest.MonkeyPatch) -> None:
    def never() -> EngineClient:
        raise AssertionError("there is no engine")

    monkeypatch.setattr(engine_steps, "get_client", never)
    monkeypatch.setattr(get_settings(), "engine_url", "")
    assert engine_steps.on_engine() == frozenset() and engine_steps.why_off() == {}
    assert engine_steps.problem() is None
    monkeypatch.setattr(get_settings(), "engine_url", ENGINE)
    monkeypatch.setattr(get_settings(), "gpu_choice", "none")
    assert set(reasons().values()) == {"not_deployed"} and engine_steps.on_engine() == ALL
    assert engine_steps.problem() is None


def test_an_upload_leaves_out_what_nothing_here_does(
    monkeypatch: pytest.MonkeyPatch, saved: AnalysisSettings
) -> None:
    """Refusing the saved steps here would fail the import, and with it the recording."""
    fake = FakeJobs().install(monkeypatch)
    ctx = cast(JobContext, SimpleNamespace(session=lambda: scope(FakeDb(fake))))
    saved.steps = ["vad", "noise"]

    def queued(engine: str) -> list[str]:
        monkeypatch.setattr(get_settings(), "engine_url", engine)
        fake.rows.clear()
        ingest._queue_analysis(ctx, 1)
        return kinds(list(fake.rows.values()))

    assert queued("") == ["analyze", "vad"]
    assert queued(ENGINE) == ["analyze", "vad", "understand"]
    saved.engine_steps_off = ["noise"]
    assert queued(ENGINE) == ["analyze", "vad"]


def test_a_retried_step_of_a_model_here_goes_to_the_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeJobs().install(monkeypatch)
    monkeypatch.setattr(jobs.views, "job", lambda _db, job: job)
    options = AnalyzeOptions(event_threshold=0.6).model_dump()
    old = fake.new(JobKind.events, status=JobStatus.failed, params={"options": options})
    new = jobs.retry_job(cast(Session, FakeDb(fake)), old.public_id)
    assert new.kind == JobKind.events
    monkeypatch.setattr(get_settings(), "engine_url", ENGINE)
    new = jobs.retry_job(cast(Session, FakeDb(fake)), old.public_id)
    assert (new.kind, new.params["steps"]) == (JobKind.understand, ["events"])
    assert new.params["options"]["event_threshold"] == 0.6


@pytest.mark.parametrize("operation", ["tag", "label"])
def test_a_chat_tool_that_names_no_threshold_chooses_none(
    build: Any, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    asked: list[AnalyzeOptions] = []
    monkeypatch.setattr(tool, "build_analyze_chain", lambda *a, **_: asked.append(a[3]))
    spec = tool.OPERATIONS[operation]
    for params in ({}, {"threshold": 0.3}):
        spec.build(cast(Session, None), spec.params.model_validate(params), 1, cast(Any, None))
    assert [o.event_threshold for o in asked] == [None, 0.3]


def test_an_old_voice_job_goes_to_the_engine_or_says_where_it_went(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = FakeJobs().install(monkeypatch)
    monkeypatch.setattr(jobs.views, "job", lambda _db, job: job)
    params = {"options": AnalyzeOptions().model_dump()}
    old = fake.new(JobKind.voice, status=JobStatus.failed, params=params)
    monkeypatch.setattr(get_settings(), "engine_url", ENGINE)
    new = jobs.retry_job(cast(Session, FakeDb(fake)), old.public_id)
    assert (new.kind, new.params["steps"]) == (JobKind.understand, ["voice"])
    with pytest.raises(JobFailed, match="the audio engine measures voices now"):
        load_handler(JobKind.voice)(cast(JobContext, None))


def test_every_reason_of_the_contract_has_words_for_the_user() -> None:
    """Listed from the contract by hand; `busy` and `internal` say no more than their code. The last two
    lines are this app's own."""
    known = "deadline does_not_fit no_room paused live_open not_in_stack not_installed not_offered"
    known += " no_job"
    known += " licence load_failed no_turns needs_original hits_truncated result_too_large"
    known += " malformed_result no_report after_restart"
    known += " switched_off not_deployed unreachable transcript_without_language"
    assert set(WHY) == set(known.split())
