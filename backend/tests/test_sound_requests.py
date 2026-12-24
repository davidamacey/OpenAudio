"""Requests for noise removal and separation: what is asked for, what of before is still understood, and
what is refused before a job is made."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind, JobStatus, RequestedVia
from app.engine.client import EngineClient
from app.jobs import flow
from app.jobs.params import validate
from app.schemas.recordings import BatchRequest, CleanRequest, SeparateRequest
from app.services import analysis_defaults, engine_steps, jobs, tool, work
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


def test_looking_for_the_places_at_any_cost_is_offered_nowhere() -> None:
    """No engine has a model for it; a caller of the contract that asks all the same gets the reason."""
    assert SeparateRequest.model_validate({"prompt": "a", "find_spans": "on"}).find_spans == "on"
    field = SeparateRequest.model_json_schema()["properties"]["find_spans"]
    assert field["enum"] == ["auto", "off"] and field["default"] == "auto"
    assert "find_spans" not in tool.OPERATIONS["separate"].summary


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
