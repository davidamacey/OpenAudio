"""An install with two engines: which one makes a file, what each is shown, and what is said of one that is away."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.routes import system as system_routes
from app.core.config import Settings, get_settings
from app.engine import client as client_module
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient, sound_clients
from app.engine.errors import EngineBroken
from app.engine.reasons import WHY
from app.engine.routing import sound_route
from app.schemas.system import Check, Readiness
from app.services import engine_models, engine_steps, sound_tools, system
from app.storage.base import Storage
from tests.engine.fake_engine import SECRET, FakeEngine, off, serving

SOUND_SECRET = "made-up-secret-of-the-sound-engine-0123456789"
NO_STORE = cast(Storage, None)
DENOISE, SEPARATE = "media.denoise", "media.separate"


@dataclass
class Two:
    main: FakeEngine
    sound: FakeEngine

    def asked(self) -> dict[str, str | None]:
        """What would be answered to a request for each file, from new answers."""
        fresh()
        why = engine_steps.why_sound_off()
        return {task: why[task].reason if task in why else None for task in system.SOUND}

    def goes_to(self, task: str) -> str:
        fresh()
        route = sound_route(task, sound_clients(), EngineClient.capacity)
        return "sound" if route.engine is client_module.get_sound_client() else "main"


def fresh() -> None:
    engine_steps.forget()
    engine_models.forget()
    client_module._client.cache_clear()


@pytest.fixture
def two(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Two]:
    settings = get_settings()
    for name, text in (("main", SECRET), ("sound", SOUND_SECRET)):
        (tmp_path / name).write_text(text)
    found = Two(FakeEngine(), FakeEngine())
    found.main.features = ["admin.models", "jobs.analysis.events", "media.loudness"]
    found.sound.features = [DENOISE, SEPARATE]
    found.sound.secret = SOUND_SECRET
    fresh()
    with serving(found.main) as main, serving(found.sound) as sound:
        monkeypatch.setattr(settings, "engine_url", f"http://{main}")
        monkeypatch.setattr(settings, "engine_secret_file", tmp_path / "main")
        monkeypatch.setattr(settings, "engine_sound_url", f"http://{sound}")
        monkeypatch.setattr(settings, "engine_sound_secret_file", tmp_path / "sound")
        yield found
    fresh()


def gone(monkeypatch: pytest.MonkeyPatch, setting: str) -> None:
    monkeypatch.setattr(get_settings(), setting, "http://127.0.0.1:9")


# --- the rule ---------------------------------------------------------------------------------------


def test_the_engine_for_sounds_comes_first_when_both_have_the_work(two: Two) -> None:
    two.main.features += [DENOISE, SEPARATE]
    assert [two.goes_to(task) for task in ("separation", "enhance")] == ["sound", "sound"]


def test_what_an_engine_does_not_serve_goes_to_the_one_that_does(two: Two) -> None:
    """By what each says, not by its address."""
    two.main.features += [DENOISE]
    two.sound.features = [SEPARATE]
    assert (two.goes_to("separation"), two.goes_to("enhance")) == ("sound", "main")
    assert two.asked() == {"enhance": None, "separation": None}
    two.main.features, two.sound.features = [DENOISE, SEPARATE], []
    assert (two.goes_to("separation"), two.goes_to("enhance")) == ("main", "main")


@pytest.mark.parametrize(
    ("reason", "engine"),
    [
        ("not_in_stack", "main"),
        ("not_installed", "main"),
        ("not_offered", "main"),
        ("paused", "sound"),
        ("no_room", "sound"),
        ("load_failed", "sound"),
        ("licence", "sound"),
    ],
)
def test_an_engine_keeps_the_work_it_cannot_do_now(two: Two, reason: str, engine: str) -> None:
    two.main.features += [SEPARATE]
    two.sound.capabilities = [off("separation", reason, "sam")]
    assert two.goes_to("separation") == engine
    assert two.asked()["separation"] == (None if engine == "main" else reason)


def test_what_neither_has_is_told_with_the_reason_of_the_sound_engine(two: Two) -> None:
    two.sound.features = [DENOISE]
    two.sound.capabilities = [off("separation", "not_installed", "sam")]
    two.main.capabilities = [off("separation", "not_offered")]
    assert two.asked() == {"enhance": None, "separation": "not_installed"}


def test_no_fallback_to_the_first_engine(two: Two, monkeypatch: pytest.MonkeyPatch) -> None:
    """It would load SAM Audio beside speech. What is away is not known, so nothing is refused either."""
    two.main.features += [DENOISE, SEPARATE]
    gone(monkeypatch, "engine_sound_url")
    assert two.asked() == {"enhance": None, "separation": None}
    fresh()
    with pytest.raises(EngineBroken, match=r"^sound engine: the engine cannot be reached"):
        sound_route("separation", sound_clients(), EngineClient.capacity)
    assert two.main.capacity_calls == 0, "not even asked"
    assert engine_steps.problem() is None, "the other one is not blamed"


def test_the_page_is_told_what_the_engine_that_separates_can_do(
    two: Two, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`GET /sound-tools`: that engine also looks for the places of a sound, so the other's model is no help."""

    def find_spans() -> list[str]:
        fresh()
        return list(sound_tools.tools().separation.find_spans)

    finder = pb.CapabilityStatus(name="sound_spans", state="on")
    two.main.features += [SEPARATE, "jobs.analysis.sound_spans"]
    two.main.capabilities = [finder]
    assert find_spans() == ["auto", "off"]
    two.sound.features.append("jobs.analysis.sound_spans")
    two.sound.capabilities = [finder]
    assert find_spans() == ["auto", "off", "on"]
    two.sound.capabilities = [off("sound_spans", "not_installed")]
    assert find_spans() == ["auto", "off"]
    two.sound.features = [DENOISE]
    assert find_spans() == ["auto", "off", "on"], "the first one separates now"
    two.sound.capabilities = [off("noise_removal", "load_failed")]
    fresh()
    told = sound_tools.tools()
    assert (told.enhance.ready, told.separation.ready) == (False, True)
    assert told.enhance.reason == "no noise removal: its model could not be loaded"
    gone(monkeypatch, "engine_sound_url")
    assert find_spans() == ["auto", "off"], "not known, and not the first one's answer"


def test_the_sound_engine_works_without_the_first(
    two: Two, monkeypatch: pytest.MonkeyPatch
) -> None:
    gone(monkeypatch, "engine_url")
    assert two.goes_to("separation") == "sound"
    assert str(engine_steps.problem()).startswith("the engine cannot be reached")


def test_each_engine_is_shown_its_own_secret_only(two: Two) -> None:
    two.main.features += [DENOISE]
    two.sound.features = [SEPARATE]
    two.goes_to("enhance")
    shown = [{m["authorization"] for m in e.metadata} for e in (two.main, two.sound)]
    assert shown == [{f"Bearer {SECRET}"}, {f"Bearer {SOUND_SECRET}"}]


def test_with_one_engine_it_does_everything(two: Two, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "engine_sound_url", "")
    two.main.features += [SEPARATE]
    assert two.asked() == {"enhance": "not_offered", "separation": None}
    assert len(sound_clients()) == 1 and list(engine_steps.answers()) == ["main"]
    monkeypatch.setattr(get_settings(), "gpu_choice", "none")
    assert two.asked() == dict.fromkeys(("enhance", "separation"), "not_deployed")
    assert engine_steps.answers() == {}


# --- what is shown ----------------------------------------------------------------------------------


def test_each_engine_is_described_as_it_describes_itself(two: Two) -> None:
    two.main.described = {
        "gpu": pb.Gpu(name="Card A", total_mb=12288),
        "resident_models": ["whisper", "diar"],
        "queue_depth": {"bulk": 2, "interactive": 1},
    }
    two.sound.described = {"gpu": pb.Gpu(name="Card B", total_mb=49140)}
    main, sound = system.engines()
    assert (main.name, main.card, main.memory_total_mb) == ("main", "Card A", 12288)
    assert main.loaded_models == ["diar", "whisper"] and main.queued == 3
    assert main.serves == ["events"] and main.version == "0.8.0"
    assert (sound.name, sound.card, sound.queued) == ("sound", "Card B", 0)
    assert sound.serves == ["enhance", "separation"]


def test_an_engine_without_a_card_has_none(two: Two) -> None:
    assert [(e.card, e.memory_total_mb) for e in system.engines()] == [(None, None)] * 2


def test_a_sound_engine_that_is_down_is_said_beside_one_that_works(
    two: Two, monkeypatch: pytest.MonkeyPatch
) -> None:
    gone(monkeypatch, "engine_sound_url")
    monkeypatch.setattr(system, "_steps_in_use", frozenset)
    main, sound = system.engines()
    assert main.answers and main.problem is None
    assert not sound.answers and "cannot be reached" in str(sound.problem)
    assert system._check_engine(get_settings()) == Check(status="ok")
    check = system._check_sound_engine()
    assert check.status == "degraded"
    assert "noise removal and separation wait for it" in str(check.detail)


@pytest.mark.parametrize(
    ("features", "rows", "said"),
    [
        ([DENOISE, SEPARATE], [], None),
        # Nobody chose it, and the engine has work.
        ([DENOISE], [off("separation", "not_installed", "sam")], None),
        ([DENOISE], [off("separation", "load_failed", "sam")], "its model could not be loaded"),
        (
            [],
            [off("separation", "not_installed", "sam"), off("noise_removal", "not_installed")],
            "run ./openaudio.sh engine-models --choose",
        ),
    ],
)
def test_a_sound_engine_without_work_or_with_a_fault_is_said(
    two: Two, features: list[str], rows: list[pb.CapabilityStatus], said: str | None
) -> None:
    two.sound.features, two.sound.capabilities = features, rows
    check = system._check_sound_engine()
    if said is None:
        assert check == Check(status="ok")
    else:
        assert check.status == "degraded" and said in str(check.detail)


def test_the_second_engine_has_a_check_of_its_own(
    two: Two, monkeypatch: pytest.MonkeyPatch
) -> None:
    ok = Check(status="ok")
    for name in ("_check_db", "_check_redis", "_check_storage", "_check_workers"):
        monkeypatch.setattr(system, name, lambda *_: ok)
    monkeypatch.setattr(system, "_steps_in_use", frozenset)
    assert "sound engine" in system.readiness(get_settings(), NO_STORE).checks
    monkeypatch.setattr(get_settings(), "engine_sound_url", "")
    assert "sound engine" not in system.readiness(get_settings(), NO_STORE).checks


@pytest.mark.parametrize(("state", "code"), [("ok", 200), ("degraded", 200), ("fail", 503)])
def test_a_server_that_is_only_limited_is_ready(
    monkeypatch: pytest.MonkeyPatch, state: str, code: int
) -> None:
    found = Readiness.model_validate({"status": state, "checks": {}})
    monkeypatch.setattr(system, "readiness", lambda *_: found)
    app = FastAPI()
    app.include_router(system_routes.health_router)
    assert TestClient(app).get("/health/ready").status_code == code


def test_the_guide_says_what_to_do_for_every_reason() -> None:
    """Neither a reason without advice nor advice for one that no longer exists."""
    guide = Path(__file__).parents[2] / "docs/engine.md"
    table = guide.read_text(encoding="utf-8").split("## Reasons, and what to do")[1]
    assert set(re.findall(r"^\| `(\w+)` \|", table, re.MULTILINE)) == set(WHY)


# --- what is refused at the start -------------------------------------------------------------------

URL, OTHER = "http://ot-engine:8711", "http://ot-engine-sound:8711"


@pytest.mark.parametrize(
    ("sound_url", "secret", "why"),
    [
        (OTHER, None, "without ENGINE_SOUND_SECRET_FILE"),
        (OTHER, "", "without ENGINE_SOUND_SECRET_FILE"),
        (OTHER, "first", "each engine has a secret of its own"),
        (OTHER, "missing", "there is no file"),
        (URL, "second", "are the same engine"),
        ("http://OT-engine", "second", "are the same engine"),
        ("http://ot-engine:8711/", "second", "are the same engine"),
        ("https://ot-engine-sound", "second", "must look like http://ot-engine:8711"),
    ],
)
def test_a_second_engine_that_cannot_be_one_is_refused(
    tmp_path: Path, sound_url: str, secret: str | None, why: str
) -> None:
    for name in ("first", "second"):
        (tmp_path / name).write_text("x")
    values = {
        "postgres_password": "p4ss-made-up",
        "redis_password": "r3dis-made-up",
        "engine_url": URL,
        "engine_secret_file": tmp_path / "first",
        "engine_sound_url": sound_url,
    }
    if secret is not None:
        values["engine_sound_secret_file"] = tmp_path / secret if secret else ""
    with pytest.raises(ValidationError, match=why) as refused:
        Settings.model_validate(values)
    # It would quote all the settings, the start and the end of them in full.
    assert "input_value" not in str(refused.value), "the log would have the passwords"
    good = {**values, "engine_sound_url": OTHER, "engine_sound_secret_file": tmp_path / "second"}
    assert Settings.model_validate(good).has_sound_engine
    alone = {**values, "engine_sound_url": "", "engine_sound_secret_file": ""}
    assert Settings.model_validate(alone).engine_sound_secret_file is None
