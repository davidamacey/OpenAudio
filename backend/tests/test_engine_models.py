"""What the health check says of the engine: not there, answering without its models, or whole."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.core.config import get_settings
from app.engine._gen import engine_pb2 as pb
from app.engine.client import get_client
from app.schemas.system import Check
from app.services import engine_models, engine_steps, system
from tests.engine.fake_engine import SECRET, FakeEngine, off, serving

IN_USE: set[Any] = set()


@pytest.fixture(autouse=True)
def nothing_remembered(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    IN_USE.clear()
    monkeypatch.setattr(system, "_steps_in_use", lambda: frozenset(IN_USE))
    engine_steps.forget()
    engine_models.forget()
    yield
    engine_steps.forget()
    engine_models.forget()


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeEngine]:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    fake = FakeEngine()
    fake.features += [f"jobs.analysis.{slot}" for slot in ("affect", "language", "noise")]
    with serving(fake) as address:
        monkeypatch.setattr(get_settings(), "engine_url", f"http://{address}")
        monkeypatch.setattr(get_settings(), "engine_secret_file", secret)
        yield fake


def model(
    name: str, state: pb.ModelSetState = pb.MODEL_SET_STATE_INSTALLED, **more: Any
) -> pb.ModelSetStatus:
    flags: dict[str, Any] = {"in_stack": True, "licence_accepted": True, **more}
    return pb.ModelSetStatus(name=name, state=state, **flags)


MISSING = pb.MODEL_SET_STATE_NOT_INSTALLED
FAILED = pb.MODEL_SET_STATE_FAILED
STALE = pb.MODEL_SET_STATE_STALE


def test_a_whole_engine_is_ok(engine: FakeEngine) -> None:
    engine.model_sets = [
        model("diar"),
        model("ced-base", MISSING, optional=True),
        model("of-another-stack", MISSING, in_stack=False),
        # Never chosen: nobody accepted its licence.
        model("sam", FAILED, optional=True, licence_required=True, licence_accepted=False),
    ]
    assert system._check_engine(get_settings()) == Check(status="ok")


def test_missing_models_are_named_with_the_command(engine: FakeEngine) -> None:
    """The app is ready all the same: uploads, playback and labels need no engine."""
    engine.model_sets = [
        model("diar", MISSING),
        model("vad"),
        model("ced-base", STALE, optional=True),
        model("dpdfnet", FAILED, optional=True),
    ]
    assert system._check_engine(get_settings()) == Check(
        status="degraded",
        detail=(
            "degraded: models not installed: diar, ced-base (another version), dpdfnet (damaged); "
            "run ./openaudio.sh engine-models"
        ),
    )


def test_readiness_without_an_engine(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    monkeypatch.setattr(get_settings(), "engine_url", "http://127.0.0.1:9")
    monkeypatch.setattr(get_settings(), "engine_secret_file", secret)
    check = system._check_engine(get_settings())
    assert check.status == "degraded"
    assert str(check.detail).startswith("degraded: engine not reachable: ")


def test_an_engine_that_goes_away_between_the_questions(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_steps, "problem", lambda: None)
    monkeypatch.setattr(get_settings(), "engine_url", "http://127.0.0.1:9")
    assert "its models are not known" in str(system._check_engine(get_settings()).detail)


def test_an_answer_is_reused_for_a_while(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine.model_sets = [model("diar", MISSING)]
    assert "diar" in str(engine_models.problem(()))
    engine.model_sets = [model("diar")]
    assert "diar" in str(engine_models.problem(()))
    monkeypatch.setattr(engine_models, "TTL_S", 0.0)
    assert engine_models.problem(()) is None


def detail(engine: FakeEngine) -> str | None:
    """A fresh look."""
    engine_steps.forget()
    engine_models.forget()
    get_client()._capacity = None
    return system._check_engine(get_settings()).detail


def test_an_optional_set_is_named_when_a_step_in_use_needs_it(engine: FakeEngine) -> None:
    engine.model_sets = [model("diar"), model("ced-base", MISSING, optional=True)]
    engine.features.remove("jobs.analysis.events")
    engine.capabilities = [off("events", "not_installed", "ced-base", "ced-small", defaults=1)]
    assert detail(engine) is None, "nobody asks for sound events"
    IN_USE.add("events")
    assert detail(engine) == (
        "degraded: models not installed: ced-base (for events); "
        "run ./openaudio.sh engine-models --choose"
    )


def test_a_step_without_a_default_model_names_its_choices(engine: FakeEngine) -> None:
    IN_USE.update({"emotion", "language"})
    engine.features = ["admin.models"]
    engine.capabilities = [
        off("emotion", "not_installed", "small", "large"),
        off("spoken_language", "not_installed"),
    ]
    found = str(detail(engine))
    assert "small or large (for emotion), the model for language" in found


def test_what_is_there_and_does_not_run_is_said_with_the_engines_reason(engine: FakeEngine) -> None:
    engine.model_sets = [
        model("diar", off_reason="load_failed"),
        model("ced-base", optional=True, off_reason="paused"),
        model("clap", MISSING, job=pb.ModelInstallJob(phase=pb.MODEL_INSTALL_PHASE_VERIFYING)),
        model("never-chosen", MISSING, optional=True, off_reason="not_installed"),
    ]
    assert detail(engine) == (
        "degraded: engine not ready: clap (verifying), diar (its model could not be loaded), "
        "ced-base (it is paused on the engine)"
    )


def test_a_step_in_use_that_the_engine_does_not_offer_is_said(engine: FakeEngine) -> None:
    IN_USE.update({"events", "noise"})
    engine.features = ["admin.models", "jobs.analysis.events"]
    engine.capabilities = [off("events", "paused", "ced-base")]
    engine.model_sets = [model("ced-base", optional=True, off_reason="paused")]
    assert detail(engine) == (
        "degraded: engine not ready: ced-base (it is paused on the engine), "
        "noise (the engine does not offer it)"
    )


READ_ONLY = "the engine's model folder is read-only, so models cannot be installed, removed or converted from here"


def install_failed(why: str) -> pb.ModelInstallJob:
    return pb.ModelInstallJob(
        phase=pb.MODEL_INSTALL_PHASE_FAILED,
        failure=pb.ModelInstallFailure.Value(f"MODEL_INSTALL_FAILURE_{why}"),
        message="/models/engine/diar: Read-only file system (os error 30)",
    )


def test_an_install_that_failed_on_a_read_only_store_says_so(engine: FakeEngine) -> None:
    engine.model_sets = [model("diar", MISSING, job=install_failed("NOT_WRITABLE"))]
    assert detail(engine) == (
        "degraded: models not installed: diar; run ./openaudio.sh engine-models; " + READ_ONLY
    )


def test_a_precision_change_that_failed_there_leaves_the_engine_whole(engine: FakeEngine) -> None:
    """The model runs as before: nothing is degraded, and the reason is on the page all the same."""
    engine.model_sets = [
        model("whisper-native", job=install_failed("NOT_WRITABLE")),
        model("diar", job=install_failed("NOT_WRITABLE")),
    ]
    assert detail(engine) == READ_ONLY
    assert system._check_engine(get_settings()).status == "ok"


def test_another_failure_does_not_blame_the_folder(engine: FakeEngine) -> None:
    """By the engine's code: its text is for the log."""
    engine.model_sets = [model("diar", job=install_failed("DOWNLOAD"))]
    assert detail(engine) is None
