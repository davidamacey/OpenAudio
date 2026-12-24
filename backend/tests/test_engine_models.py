"""What the health check says of the engine: not there, answering without its models, or whole."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from app.core.config import get_settings
from app.engine._gen import engine_pb2 as pb
from app.schemas.system import Check
from app.services import engine_models, engine_steps, system
from tests.engine.fake_engine import SECRET, FakeEngine, serving


@pytest.fixture(autouse=True)
def nothing_remembered() -> Iterator[None]:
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
    with serving(fake) as address:
        monkeypatch.setattr(get_settings(), "engine_url", f"http://{address}")
        monkeypatch.setattr(get_settings(), "engine_secret_file", secret)
        yield fake


def model(
    name: str, state: pb.ModelSetState = pb.MODEL_SET_STATE_INSTALLED, **more: bool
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
    assert system._check_engine() == Check(status="ok")


def test_missing_models_are_named_with_the_command(engine: FakeEngine) -> None:
    """The app is ready all the same: uploads, playback and labels need no engine."""
    engine.model_sets = [
        model("diar", MISSING),
        model("vad"),
        model("ced-base", STALE, optional=True),
        model("dpdfnet", FAILED, optional=True),
    ]
    assert system._check_engine() == Check(
        status="ok",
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
    check = system._check_engine()
    assert check.status == "ok"
    assert str(check.detail).startswith("degraded: engine not reachable: ")


def test_an_engine_that_goes_away_between_the_questions(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine_steps, "problem", lambda: None)
    monkeypatch.setattr(get_settings(), "engine_url", "http://127.0.0.1:9")
    assert "its models are not known" in str(system._check_engine().detail)


def test_an_answer_is_reused_for_a_while(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine.model_sets = [model("diar", MISSING)]
    assert "diar" in str(engine_models.problem())
    engine.model_sets = [model("diar")]
    assert "diar" in str(engine_models.problem())
    monkeypatch.setattr(engine_models, "TTL_S", 0.0)
    assert engine_models.problem() is None
