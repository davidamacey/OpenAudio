"""An install that uses the engine of an OpenTranscribe stack (ENGINE_SHARED): there it is a named client that may
not manage the engine, reads files of one folder only and has four places."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import grpc
import pytest

from app.core.config import Settings, get_settings
from app.engine import reasons
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import build_request
from app.engine.client import EngineClient, get_client
from app.engine.errors import EngineBroken, EngineBusy, EngineError, EngineRefused, engine_error
from app.engine.media_calls import denoise_request, refusal_in_words, separate_request
from app.engine.source import source_for
from app.schemas.recordings import AnalyzeOptions, CleanRequest, SeparateRequest
from app.schemas.system import Check
from app.services import engine_models, engine_steps, system
from tests.engine.fake_engine import SECRET, FakeEngine, off, refuse, serving

FOLDER = "/scratch/clients/openaudio"
PLACES = 4
KEY = "recordings/r/original.mp3"
LIBRARY = "OpenTranscribe's model library"
IN_USE: set[Any] = set()


class SharedEngine(FakeEngine):
    """What the engine holds a named client to (`grpc/scope.rs` and `grpc/auth.rs` there): its folder, the class
    `bulk`, no `deployment_choice`, and its places."""

    def __init__(self) -> None:
        super().__init__()
        self.features += ["jobs.asr", "jobs.asr.deployment_choice", "jobs.assembly"]
        self.features += ["jobs.assembly.assigned", "jobs.diarize"]
        self.at_work = 0

    def _enter(self, request: Any, context: grpc.ServicerContext) -> None:
        super()._enter(request, context)
        invalid = grpc.StatusCode.INVALID_ARGUMENT
        if hasattr(request, "source"):
            path = request.source.scratch_path
            if not path.startswith(f"{FOLDER}/") or ".." in path:
                refuse(context, invalid, "INVALID_REQUEST")
            if self.at_work >= PLACES:
                busy = grpc.StatusCode.RESOURCE_EXHAUSTED
                refuse(context, busy, "QUEUE_FULL", retry_after_s=1)
        if hasattr(request, "priority") and request.priority != pb.PRIORITY_BULK:
            refuse(context, invalid, "INVALID_REQUEST")
        if isinstance(request, pb.SubmitRequest) and request.asr.deployment_choice:
            refuse(context, grpc.StatusCode.PERMISSION_DENIED, "NOT_ALLOWED")


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """As the containers of a shared install without a card get them."""
    found = get_settings()
    monkeypatch.setattr(found, "engine_shared", True)
    monkeypatch.setattr(found, "engine_files_root", FOLDER)
    monkeypatch.setattr(found, "gpu_choice", "none")
    return found


@pytest.fixture
def engine(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[SharedEngine]:
    IN_USE.clear()
    monkeypatch.setattr(system, "_steps_in_use", lambda: frozenset(IN_USE))
    engine_steps.forget()
    engine_models.forget()
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    fake = SharedEngine()
    with serving(fake) as address:
        monkeypatch.setattr(settings, "engine_url", f"http://{address}")
        monkeypatch.setattr(settings, "engine_secret_file", secret)
        yield fake
    engine_steps.forget()
    engine_models.forget()


def speech(client: EngineClient) -> pb.SubmitRequest:
    return build_request(
        job_id=UUID(int=1),
        recording_id=UUID(int=2),
        key=KEY,
        duration_s=12.0,
        slots=["transcription", "diarization"],
        windows=[],
        options=AnalyzeOptions(),
        deadline_s=60,
        offered=client.capacity().features,
    )


def submit(client: EngineClient) -> pb.JobResult:
    return client.run_job(speech(client), on_tick=lambda: None, timeout_s=20)


# --- where it is, and what is sent ------------------------------------------------------------------


def test_a_shared_engine_is_there_without_a_card_here(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GPU_DEVICE_ID", "none")
    monkeypatch.setenv("ENGINE_URL", "http://ot-engine:8711")
    assert not Settings().has_engine and not Settings().has_sound_engine
    monkeypatch.setenv("ENGINE_SHARED", "true")
    assert Settings().has_engine and Settings().has_sound_engine


def test_the_engine_takes_every_job_as_this_app_sends_it(engine: SharedEngine) -> None:
    done = pb.JobResult(audio_duration_s=3)
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=done)]))
    engine.on("Loudness", lambda *_: pb.LoudnessResponse(integrated_lufs=-20))
    engine.on("Denoise", lambda *_: iter([pb.DenoiseResponse(fraction=1)]))
    engine.on("Separate", lambda *_: iter([pb.SeparateResponse(fraction=1)]))
    client = get_client()
    again: dict[str, Any] = {"on_tick": lambda: None, "timeout_s": 20}
    assert submit(client) == done
    loudness = pb.LoudnessRequest(source=source_for(KEY), deadline_s=60)
    assert client.loudness(loudness, **again).integrated_lufs == -20
    named: dict[str, Any] = {"recording_id": UUID(int=2), "key": KEY, "deadline_s": 60}
    with client.denoise(denoise_request(CleanRequest(), **named), **again) as cleaned:
        assert [m.fraction for m in cleaned] == [1]
    taken = separate_request(SeparateRequest(prompt="rain"), duration_s=12.0, **named)
    with client.separate(taken, **again) as parts:
        assert [m.fraction for m in parts] == [1]
    sent = {r.source.scratch_path for r in engine.requests if hasattr(r, "source")}
    assert sent == {f"{FOLDER}/media/{KEY}"}


def test_a_job_over_the_places_waits_and_does_not_fail(engine: SharedEngine) -> None:
    done = pb.JobResult(audio_duration_s=3)
    engine.on("Submit", lambda *_: iter([pb.JobEvent(result=done)]))
    engine.at_work = PLACES
    with pytest.raises(EngineBusy) as caught:
        submit(get_client())
    assert caught.value.retry_after_s == 1 and str(caught.value).startswith("the engine is busy")
    engine.at_work = PLACES - 1
    assert submit(get_client()) == done


# --- what is said when it does not work -------------------------------------------------------------


def test_a_wrong_secret_says_so_and_how_to_copy_it_again(
    engine: SharedEngine, settings: Settings
) -> None:
    engine.secret = "a-new-one-made-by-opentranscribe"
    with pytest.raises(EngineRefused) as caught:
        submit(get_client())
    assert "does not accept this app's secret" in str(caught.value)
    assert "./setup-openaudio.sh" in str(caught.value)
    check = system._check_engine(settings)
    assert check.status == "degraded" and "./setup-openaudio.sh" in str(check.detail)


def test_a_call_that_is_not_open_to_a_client_says_so(engine: SharedEngine) -> None:
    engine.on("Submit", lambda _r, c: refuse(c, grpc.StatusCode.PERMISSION_DENIED, "NOT_ALLOWED"))
    with pytest.raises(EngineRefused, match="does not allow this app to make this call"):
        submit(get_client())


def test_an_engine_that_is_away_is_said_to_be_opentranscribes(
    engine: SharedEngine, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "engine_url", "http://127.0.0.1:9")
    with pytest.raises(EngineBroken) as caught:
        get_client().capacity()
    assert not caught.value.counted, "its jobs wait"
    assert "--with-engine-share" in str(caught.value)
    assert "--with-engine-share" in str(system._check_engine(settings).detail)


def test_a_missing_model_names_opentranscribes_library(settings: Settings) -> None:
    assert LIBRARY in reasons.in_words("not_installed")
    assert LIBRARY in reasons.in_words("licence")
    assert LIBRARY not in reasons.in_words("paused")

    def refused(reason: str) -> EngineError:
        return engine_error("FAILED_PRECONDITION", reason=reason, action="FINAL")

    missing = refused("MODEL_NOT_INSTALLED")
    assert isinstance(missing, EngineRefused) and LIBRARY in refusal_in_words(missing)
    assert LIBRARY in str(refused("LICENCE_NOT_ACCEPTED"))
    assert LIBRARY not in str(refused("DURATION_LIMIT"))


def test_an_engine_of_our_own_names_no_other_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "engine_shared", False)
    said = [reasons.in_words(code) for code in reasons.WHY]
    said += [
        str(engine_error("FAILED_PRECONDITION", reason="MODEL_NOT_INSTALLED", action="FINAL")),
        str(engine_error("UNAVAILABLE")),
        str(engine_error("UNAUTHENTICATED")),
    ]
    assert not [text for text in said if "OpenTranscribe" in text]


def test_health_names_only_the_models_this_app_needs(
    engine: SharedEngine, settings: Settings
) -> None:
    """The others are OpenTranscribe's business, and so is a model folder it cannot write."""
    missing, there = pb.MODEL_SET_STATE_NOT_INSTALLED, pb.MODEL_SET_STATE_INSTALLED
    failed = pb.ModelInstallJob(
        phase=pb.MODEL_INSTALL_PHASE_FAILED, failure=pb.MODEL_INSTALL_FAILURE_NOT_WRITABLE
    )
    engine.model_sets = [
        pb.ModelSetStatus(name="diar", state=missing, in_stack=True, job=failed),
        pb.ModelSetStatus(name="pii", state=there, in_stack=True, off_reason="paused"),
        pb.ModelSetStatus(name="ced-base", state=missing, in_stack=True, optional=True),
    ]
    engine.capabilities = [off("events", "not_installed", "ced-base", defaults=1)]
    assert system._check_engine(settings) == Check(status="ok")
    IN_USE.add("events")
    engine_steps.forget()
    engine_models.forget()
    assert system._check_engine(settings) == Check(
        status="degraded",
        detail=f"degraded: models not installed: ced-base (for events); install them in {LIBRARY}",
    )


def test_the_page_is_told_whose_engine_it_is(
    engine: SharedEngine, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert [(e.name, e.shared) for e in system.engines()] == [("main", True)]
    monkeypatch.setattr(settings, "engine_url", "http://127.0.0.1:9")
    engine_steps.forget()
    assert [(e.answers, e.shared) for e in system.engines()] == [(False, True)]
    monkeypatch.setattr(settings, "engine_shared", False)
    monkeypatch.setattr(settings, "gpu_choice", "1")
    assert [e.shared for e in system.engines()] == [False]
