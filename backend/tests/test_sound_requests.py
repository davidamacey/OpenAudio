"""Requests for noise removal and separation: what is asked for, what of before is still understood, and
what is refused before a job is made."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy.orm import Session

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.core.errors import Conflict, Invalid
from app.db.enums import JobKind, JobStatus, ModelTask, RequestedVia
from app.db.session import get_db
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.jobs import flow
from app.jobs.params import validate
from app.repositories.recordings import MakingRun
from app.schemas.recordings import BatchRequest, CleanRequest, SeparateRequest, SoundTool
from app.services import analysis_defaults, engine_steps, jobs, sound_tools, tool, work
from tests.engine.fake_engine import SECRET, FakeEngine, off, serving
from tests.job_fakes import FakeDb, FakeJobs

ENGINE = "http://ot-engine:8711"
NO_DB = cast(Session, None)  # refused before the first query


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    fake = FakeJobs().install(monkeypatch)
    monkeypatch.setattr(jobs.views, "job", lambda _db, job: job)
    return fake


@pytest.fixture
def engine(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[FakeEngine]:
    """Only the one for sounds is there."""
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    fake = FakeEngine()
    monkeypatch.setattr(get_settings(), "engine_sound_url", ENGINE)
    engine_steps.forget()
    with serving(fake) as target:
        client = EngineClient(target, secret)
        monkeypatch.setattr(engine_steps, "get_sound_client", lambda: client)
        yield fake
        client.close()
    engine_steps.forget()


# --- what is asked for ------------------------------------------------------------------------------


@pytest.mark.parametrize(("size", "preset"), [("small", "fast"), ("base", "balanced")])
def test_the_size_of_before_is_a_preset(size: str, preset: str) -> None:
    assert SeparateRequest.model_validate({"prompt": "a dog", "size": size}).preset == preset
    both = {"prompt": "a dog", "size": size, "preset": "best"}
    assert SeparateRequest.model_validate(both).preset == "best"


@pytest.mark.parametrize("size", ["large", None, ["small"], 3])
def test_a_size_that_never_was_is_refused(size: object) -> None:
    with pytest.raises(ValueError, match="size"):
        SeparateRequest.model_validate({"prompt": "a dog", "size": size})


@pytest.mark.parametrize(
    "wrong",
    [
        {"prompt": "  "},
        {"prompt": "x" * 201},
        {"start_s": 5, "end_s": 5},
        {"preset": "small"},
        {"find_spans": "always"},
        {"seed": -1},
        {"seed": 2**64},
        {"sound_spans": [{"start_s": 3, "end_s": 2}]},
        {"sound_spans": [{"start_s": 0, "end_s": 1}] * 65},
    ],
)
def test_what_the_engine_would_refuse_is_refused_here(wrong: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        SeparateRequest.model_validate({"prompt": "a dog", **wrong})


def test_a_seed_of_the_engine_can_be_asked_for_again() -> None:
    assert SeparateRequest(prompt="a dog", seed=2**64 - 1).seed == 2**64 - 1


def test_the_search_for_the_places_is_a_choice_of_the_contract() -> None:
    assert SeparateRequest.model_validate({"prompt": "a", "find_spans": "on"}).find_spans == "on"
    field = SeparateRequest.model_json_schema()["properties"]["find_spans"]
    assert field["enum"] == ["auto", "on", "off"] and field["default"] == "auto"


# --- stored jobs ------------------------------------------------------------------------------------

OLD_SEPARATION = {
    "prompt": "a dog",
    "start_s": 1.0,
    "end_s": 2.0,
    "size": "small",
    "keep_residual": False,
}
OLD_CLEAN = {"strength": 0.5, "normalize_lufs": -16.0, "score_quality": False}


@pytest.mark.parametrize(
    ("kind", "stored", "now"),
    [
        (JobKind.separation, OLD_SEPARATION, {"preset": "fast", "start_s": 1.0, "end_s": 2.0}),
        (JobKind.enhance, OLD_CLEAN, OLD_CLEAN),
    ],
)
def test_old_job_parameters_still_retry(
    fake: FakeJobs,
    monkeypatch: pytest.MonkeyPatch,
    kind: JobKind,
    stored: dict[str, Any],
    now: dict[str, Any],
) -> None:
    monkeypatch.setattr(get_settings(), "engine_url", ENGINE)
    db = FakeDb(fake)
    old = fake.new(kind, status=JobStatus.failed, params=stored, recording_id=1)
    new = jobs.retry_job(cast(Session, db), old.public_id)
    assert new.kind == kind and now.items() <= new.params.items()
    assert "size" not in new.params and new.params["first_try_at"] is None
    assert [queue for _, queue, *_ in db.sent()] == ["engine"]


def test_a_batch_of_before_keeps_its_parameters_one_level_down() -> None:
    params = work._operation_params("separate", {"prompt": "a dog", "size": "base"})
    assert validate(JobKind.separation, params)["preset"] == "balanced"


def test_a_retry_forgets_how_long_the_old_one_waited(
    fake: FakeJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "engine_url", ENGINE)
    waited = {"first_try_at": "2026-01-01T00:00:00Z", "waiting_for": "the engine is busy"}
    params = validate(JobKind.enhance, {**OLD_CLEAN, **waited})
    old = fake.new(JobKind.enhance, status=JobStatus.failed, params=params, recording_id=1)
    new = jobs.retry_job(cast(Session, FakeDb(fake)), old.public_id)
    assert new.params["first_try_at"] is None and new.params["waiting_for"] is None


# --- what they are for the jobs around them -----------------------------------------------------------


@pytest.mark.parametrize("kind", [JobKind.enhance, JobKind.separation])
def test_a_call_that_failed_is_no_step_to_go_on_without(fake: FakeJobs, kind: JobKind) -> None:
    """Unlike an analysis step of the engine, whose failure stops nothing."""
    db = FakeDb(fake)
    parent = fake.new(JobKind.pipeline, status=JobStatus.running)
    job = fake.new(kind, parent=parent, status=JobStatus.running, params={"first_try_at": "x"})
    job.deliveries = 1
    after = fake.new(JobKind.export, parent=parent)
    flow.finish(cast(Session, db), job, JobStatus.failed, error="too long")
    assert after.status == JobStatus.skipped and parent.status == JobStatus.failed
    assert flow._ENGINE not in db.info, "the engine knows no job by this id"


# --- what is refused --------------------------------------------------------------------------------


def _requests() -> list[tuple[str, Any]]:
    clean, separate = CleanRequest(), SeparateRequest(prompt="a dog")
    ids = [uuid4()]
    via = RequestedVia.ui
    return [
        ("noise removal", lambda: work.clean(NO_DB, ids[0], clean, via=via)),
        ("sound separation", lambda: work.separate(NO_DB, ids[0], separate, via=via)),
        (
            "noise removal",
            lambda: work.batch(NO_DB, BatchRequest(recording_ids=ids, operation="clean"), via=via),
        ),
        (
            "sound separation",
            lambda: work.batch(
                NO_DB,
                BatchRequest(recording_ids=ids, operation="separate", params={"prompt": "a dog"}),
                via=via,
            ),
        ),
    ]


@pytest.mark.parametrize("ask", _requests())
@pytest.mark.parametrize("url", ["", ENGINE])
def test_without_an_engine_nothing_does_it(
    monkeypatch: pytest.MonkeyPatch, ask: tuple[str, Any], url: str
) -> None:
    monkeypatch.setattr(get_settings(), "engine_url", url)
    monkeypatch.setattr(get_settings(), "gpu_choice", "none")
    what, call = ask
    with pytest.raises(Conflict) as refused:
        call()
    assert str(refused.value) == f"no {what}: the audio engine is not deployed on this install"
    assert refused.value.code == "not_ready"


@pytest.mark.parametrize("kind", [JobKind.enhance, JobKind.separation])
def test_nor_does_a_retry(fake: FakeJobs, kind: JobKind) -> None:
    old = fake.new(kind, status=JobStatus.failed, params=OLD_CLEAN, recording_id=1)
    with pytest.raises(Conflict, match="not deployed"):
        jobs.retry_job(cast(Session, FakeDb(fake)), old.public_id)


@pytest.mark.parametrize("ask", _requests())
def test_what_the_engine_lacks_is_told_at_once(engine: FakeEngine, ask: tuple[str, Any]) -> None:
    what, call = ask
    engine.features = []
    engine.capabilities = [
        off("separation", "licence", "sam"),
        off("noise_removal", "licence", "dpdfnet"),
    ]
    with pytest.raises(Conflict) as refused:
        call()
    assert (
        str(refused.value) == f"no {what}: the licence of its model is not accepted on the engine"
    )


def test_the_tools_say_what_the_engine_for_sounds_offers(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The model store of this app is never the answer."""
    monkeypatch.setattr(analysis_defaults, "switched_off", lambda _db: frozenset())
    settings = get_settings().model_copy(update={"model_store_dir": Path("/nowhere")})

    def ready() -> dict[str, str | None]:
        found = {o.id: o for o in tool.operations(NO_DB, settings).operations}
        return {name: found[name].reason for name in ("clean", "separate")}

    assert ready() == {"clean": None, "separate": None}
    engine.features = ["media.denoise"]
    engine.capabilities = [off("separation", "not_installed", "sam")]
    engine_steps.get_sound_client()._capacity = None
    assert ready() == {
        "clean": None,
        "separate": "no sound separation: its model is not installed on the engine",
    }
    with pytest.raises(Conflict, match="not installed on the engine"):
        tool._validate(NO_DB, settings, "separate", {"prompt": "a"}, 0, tool._engine_off())


def test_an_engine_that_does_not_answer_is_waited_for_by_the_job(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine.major = 2
    assert engine_steps.why_sound_off() == {}
    engine_steps.require_sound(JobKind.separation)


def test_an_engine_at_an_address_of_its_own_needs_no_card_here() -> None:
    settings = Settings()
    here = {"gpu_choice": "none", "engine_url": ENGINE}
    assert not settings.model_copy(update=here).has_sound_engine
    assert settings.model_copy(update={**here, "engine_sound_url": ENGINE}).has_sound_engine
    assert settings.model_copy(update={"engine_url": ENGINE, "gpu_choice": "1"}).has_sound_engine


# --- what the page asks before it offers them ---------------------------------------------------------


def on(name: str) -> pb.CapabilityStatus:
    return pb.CapabilityStatus(name=name, state="on")


NO_SEARCH = "no search for the places of a sound: "


@pytest.mark.parametrize(
    ("spans", "why"),
    [
        (None, "the engine does not offer it"),
        (off("sound_spans", "not_offered"), "the engine does not offer it"),
        (off("sound_spans", "no_job"), "the engine has its model, but no job can use it yet"),
        (off("sound_spans", "not_installed"), "its model is not installed on the engine"),
        (off("sound_spans", "paused"), "it is paused on the engine"),
        (on("sound_spans"), None),
    ],
)
def test_looking_for_the_places_is_offered_by_the_engine_alone(
    engine: FakeEngine, spans: pb.CapabilityStatus | None, why: str | None
) -> None:
    """By its capability alone: no job looks for places, so it advertises no feature for it."""
    engine.features = ["media.separate", "media.denoise"]
    engine.capabilities = [spans] if spans else []
    found = sound_tools.tools().separation
    assert found.ready
    assert found.find_spans == (["auto", "off"] if why else ["auto", "on", "off"])
    assert found.find_spans_reason == (why and NO_SEARCH + why)


def test_the_feature_of_a_job_is_no_search_before_a_separation(engine: FakeEngine) -> None:
    engine.features = ["media.separate", "jobs.analysis.sound_spans"]
    assert sound_tools.tools().separation.find_spans == ["auto", "off"]


@pytest.mark.parametrize("ask", ["one", "batch", "tool"])
def test_a_search_no_model_does_is_refused_at_once(
    engine: FakeEngine, monkeypatch: pytest.MonkeyPatch, ask: str
) -> None:
    monkeypatch.setattr(analysis_defaults, "switched_off", lambda _db: frozenset())
    engine.capabilities = [off("sound_spans", "not_installed", "pe-a-frame-small")]
    body = SeparateRequest(prompt="a dog", find_spans="on")
    params, via = body.model_dump(), RequestedVia.ui
    batch = BatchRequest(recording_ids=[uuid4()], operation="separate", params=params)
    calls: dict[str, Any] = {
        "one": lambda: work.separate(NO_DB, uuid4(), body, via=via),
        "batch": lambda: work.batch(NO_DB, batch, via=via),
        "tool": lambda: tool._validate(
            NO_DB, get_settings(), "separate", params, 0, tool._engine_off()
        ),
    }
    with pytest.raises(Conflict) as refused:
        calls[ask]()
    assert str(refused.value) == NO_SEARCH + "its model is not installed on the engine"
    assert refused.value.code == "not_ready"


HOURS = 3600.0
SPAN = {"start_s": 1.0, "end_s": 2.0}


@pytest.mark.parametrize(
    ("finder", "duration_s", "asked", "told"),
    [
        (True, 5 * HOURS, {}, True),
        (True, 4 * HOURS, {}, False),
        (True, None, {}, False),  # the length is not known: the engine says it
        (True, 5 * HOURS, {"end_s": 60.0}, False),
        (True, 5 * HOURS, {"start_s": 60.0}, True),
        (True, 5 * HOURS, {"sound_spans": [SPAN]}, False),
        (True, 5 * HOURS, {"sound_spans": [SPAN], "find_spans": "on"}, True),
        (True, 5 * HOURS, {"find_spans": "off"}, False),
        (False, 5 * HOURS, {}, False),  # without a model `auto` does not look
    ],
)
def test_a_recording_too_long_to_search_is_told_before_the_call(
    engine: FakeEngine,
    monkeypatch: pytest.MonkeyPatch,
    finder: bool,
    duration_s: float | None,
    asked: dict[str, Any],
    told: bool,
) -> None:
    engine.capabilities = [on("sound_spans") if finder else off("sound_spans", "not_installed")]
    rec = SimpleNamespace(duration_s=duration_s)
    monkeypatch.setattr(work, "_ready", lambda _db, _id: rec)
    monkeypatch.setattr(work, "_check_range", lambda *_: None)
    monkeypatch.setattr(work, "_single", lambda *_: "queued")
    body = SeparateRequest.model_validate({"prompt": "a dog", **asked})

    said = "queued"
    try:
        work.separate(NO_DB, uuid4(), body, via=RequestedVia.ui)
    except Invalid as refused:
        said = str(refused)
    assert said == (sound_tools.TOO_LONG_TO_SEARCH if told else "queued")
    assert "at most 4 hours at once" in sound_tools.TOO_LONG_TO_SEARCH


def test_the_page_is_told_what_a_request_would_be_told(engine: FakeEngine) -> None:
    engine.features = ["media.denoise"]
    engine.capabilities = [off("separation", "licence", "sam")]
    found = sound_tools.tools()
    assert found.enhance == SoundTool(ready=True)
    with pytest.raises(Conflict) as refused:
        work.separate(NO_DB, uuid4(), SeparateRequest(prompt="a"), via=RequestedVia.ui)
    assert (found.separation.ready, found.separation.reason) == (False, str(refused.value))


def test_an_engine_that_does_not_answer_is_no_reason_to_offer_less(engine: FakeEngine) -> None:
    """The job waits for it, so only what is not known to be there is left out."""
    engine.major = 2
    found = sound_tools.tools()
    assert found.separation.ready and found.separation.find_spans == ["auto", "off"]
    assert found.separation.find_spans_reason is None, "nobody knows"


def _get(path: str, token: str, headers: dict[str, str]) -> Response:
    values = {"postgres_password": "p1", "redis_password": "r1", "api_token": token}
    settings = Settings.model_validate(values)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: None
    with TestClient(app, raise_server_exceptions=False) as client:
        return client.get(path, headers=headers)


def test_the_route_answers_who_its_neighbours_answer() -> None:
    """There are no accounts: a page of this app may ask, a page of another site may not, and the token
    is for `/v1` alone."""
    own = _get("/api/v1/sound-tools", "s3cret-token", {})
    assert own.status_code == 200
    not_deployed = "the audio engine is not deployed on this install"
    assert own.json() == {
        "enhance": {"ready": False, "reason": f"no noise removal: {not_deployed}"},
        "separation": {
            "ready": False,
            "reason": f"no sound separation: {not_deployed}",
            "find_spans": ["auto", "off"],
            "find_spans_reason": f"no search for the places of a sound: {not_deployed}",
            "find_spans_max_s": 14400.0,
        },
    }
    rebound = {"Host": "rebind.evil.example:5473", "Sec-Fetch-Site": "same-origin"}
    here, neighbour = (
        _get(path, "", rebound) for path in ("/api/v1/sound-tools", "/api/v1/recordings")
    )
    assert here.status_code == neighbour.status_code == 400
    assert here.json() == neighbour.json()


# --- how a result was made ------------------------------------------------------------------------------


def _run(params: dict[str, Any], kind: ModelTask = ModelTask.separation) -> MakingRun:
    return MakingRun(kind, params, None, "sam-audio-small", "r7", "SAM-License", "custom-terms")


def test_a_result_says_what_ran_and_the_seed_exactly() -> None:
    span = {"start_s": 6.0, "end_s": 7.0}
    ran = {
        "prompt": "a dog",
        "start_s": 5.0,
        "end_s": None,
        "sound_spans": [span],
        "find_spans": "auto",
        "keep_residual": True,
        "preset": "fast",
        "seed": 2**63 + 5,
        "watermark": "a1b2",
        "device": "cuda",
        "precision": "bf16",
    }
    made = sound_tools.made_by(_run(ran))
    assert (made.model, made.licence, made.licence_use) == (
        "sam-audio-small",
        "SAM-License",
        "custom-terms",
    )
    assert made.separated is not None
    said = made.separated.model_dump()
    assert said == {**{k: ran[k] for k in said}, "seed": "9223372036854775813"}
    # What it says can be asked for again, digit for digit.
    again = {k: v for k, v in said.items() if k != "watermark"}
    assert SeparateRequest.model_validate(again).seed == 2**63 + 5


def test_a_result_of_before_names_no_preset_and_unreadable_ones_only_the_model() -> None:
    old = sound_tools.made_by(_run({**OLD_SEPARATION, "chunk_s": 30})).separated
    assert old is not None and old.prompt == "a dog"
    assert (old.preset, old.seed, old.watermark) == (None, None, None)
    assert sound_tools.made_by(_run({"text": "a dog"})).separated is None
    assert sound_tools.made_by(_run(OLD_CLEAN, ModelTask.enhance)).separated is None
