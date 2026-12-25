"""The four ratings of the sound: from the engine's job to the answer of `GET /recordings/{id}/quality`."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import Derivation, JobKind, JobStatus, ModelTask
from app.db.models import Job, QualityScore, Recording
from app.engine._gen import engine_pb2 as pb
from app.repositories import quality as quality_repo
from app.schemas.system import AnalysisSettings
from app.schemas.understanding import RecordingQuality
from app.services import analysis_defaults, quality, work
from app.workers.handlers import understand
from app.workers.handlers.sound_tools import _queue_quality
from tests.db import factories
from tests.db.understand_job import job, run_it, runs, submitted
from tests.engine.analysis_samples import always, answer, report, scores
from tests.engine.fake_engine import FakeEngine, off

pytestmark = pytest.mark.db

RATED = {"enjoyment": 6.5, "usefulness": 5.25, "complexity": 2.5, "production_quality": 10.25}
SPEECH = {"speech_mos": 3.5, "speech_s": 30.0, "scorer": "distillmos", "windows": []}


@pytest.fixture
def db(committed: Callable[[], Session]) -> Session:
    return committed()


@pytest.fixture
def rater(ai: FakeEngine) -> FakeEngine:
    ai.features.append("jobs.analysis.quality")
    return ai


def rated(state: str = "DONE", reason: str = "", **given: float) -> pb.Analysis:
    whole = pb.QualityWindow(end_s=60, scores=scores(**(given or RATED)))
    return pb.Analysis(slots=[report("quality", state, reason)], quality=[whole])


def rate(db: Session, rec: Recording) -> Job:
    return run_it(db, job(db, rec, ["sound_quality"]))


def told(db: Session, rec: Recording) -> RecordingQuality:
    return quality.recording_quality(db, rec.public_id)


def original(db: Session, **kw: Any) -> Recording:
    rec = factories.recording(db, original_key="recordings/x/original.mp3", **kw)
    db.commit()
    return rec


def test_the_ratings_are_stored_with_their_run_and_told_with_their_model(
    db: Session, rater: FakeEngine, sent: list
) -> None:
    """Of a recording nobody looked for speech in: it needs none."""
    rec = original(db)
    rater.on("Submit", always(answer(rated())))
    row = rate(db, rec)
    assert row.status == JobStatus.succeeded, row.error
    [request] = submitted(rater)
    assert request.analysis.quality == "auto" and not request.analysis.windows
    [run] = runs(db, rec, ModelTask.sound_quality)
    assert (run.slot, run.slot_state, run.is_current) == ("quality", "done", True)
    answered = told(db, rec)
    assert answered.sound_quality_reason is None and answered.current is not None
    found = answered.current.aesthetics
    assert found is not None
    assert (found.ce, found.cu, found.pc, found.pq) == (6.5, 5.25, 2.5, 10.25), (
        "no scale is applied"
    )
    assert (found.model, found.revision) == ("set-quality", "abc123")
    assert (found.licence, found.licence_use) == ("mit", "any")
    assert (answered.current.speech_mos, answered.current.scorer) == (None, None)


def test_the_speech_score_and_the_ratings_do_not_touch_each_other(
    db: Session, rater: FakeEngine, sent: list
) -> None:
    rec = original(db)
    rater.on("Submit", always(answer(rated())))
    for _ in range(2):  # each after the other
        spoken = factories.run(db, rec, ModelTask.quality)
        quality_repo.upsert(db, rec.id, spoken.id, SPEECH)
        db.commit()
        rate(db, rec)
        [row] = db.scalars(select(QualityScore)).all()
        assert (row.speech_mos, row.run_id, row.aes_ce) == (3.5, spoken.id, 6.5)
    quality_repo.upsert(db, rec.id, spoken.id, SPEECH)
    db.commit()
    db.refresh(row)
    assert row.aes_ce == 6.5


@pytest.mark.parametrize("asked", [False, True])
def test_a_missing_model_is_said_and_the_ratings_before_stay(
    db: Session, rater: FakeEngine, sent: list, asked: bool
) -> None:
    rec = original(db)
    rater.on("Submit", always(answer(rated())))
    rate(db, rec)
    if asked:  # it offers the step and has no model when the job comes
        lacks = pb.Analysis(slots=[report("quality", "SKIPPED", "not_installed")])
        rater.on("Submit", always(answer(lacks)))
    else:
        other = original(db)
        rater.features.remove("jobs.analysis.quality")
        rater.capabilities = [off("quality", "not_installed", "audiobox-aesthetics")]
        # The client keeps an answer of the engine for a while.
        understand.get_client()._capacity = None
        rate(db, other)
        assert told(db, other).current is None
    row = rate(db, rec)
    assert row.status == JobStatus.skipped
    assert "No sound quality result: its model is not installed" in (row.error or "")
    answered = told(db, rec)
    assert answered.sound_quality_reason == (
        "no sound quality: its model is not installed on the engine"
    )
    assert answered.current is not None and answered.current.aesthetics is not None
    assert answered.current.aesthetics.model == "set-quality"


def test_an_answer_that_is_no_rating_stores_none(
    db: Session, rater: FakeEngine, sent: list
) -> None:
    rec = original(db)
    rater.on("Submit", always(answer(rated(enjoyment=5.0))))
    assert rate(db, rec).status == JobStatus.failed
    assert db.scalars(select(QualityScore)).all() == []
    assert told(db, rec).sound_quality_reason == (
        "no sound quality: the engine's answer for it could not be read"
    )


def test_ratings_of_two_models_are_no_change(db: Session, rater: FakeEngine, sent: list) -> None:
    """Those of before have no run of their own, and no model to name."""
    parent = original(db)
    child = original(db, parent_id=parent.id, derivation=Derivation.cleaned)
    earlier = factories.run(db, parent, ModelTask.quality)
    quality_repo.upsert(db, parent.id, earlier.id, {**SPEECH, "aes_pq": 4.0})
    db.commit()
    rater.on("Submit", always(answer(rated())))
    rate(db, child)
    answered = told(db, child)
    assert answered.parent is not None and answered.parent.aesthetics is not None
    assert (answered.parent.aesthetics.pq, answered.parent.aesthetics.model) == (4.0, None)
    assert answered.delta is not None and answered.delta.aes_pq is None
    rate(db, parent)
    again = told(db, child)
    assert again.delta is not None and again.delta.aes_pq == 0.0


@pytest.mark.parametrize(
    ("steps", "kept_off", "rates"),
    [
        (["vad"], [], False),
        (["vad", "sound_quality"], [], True),
        (["vad", "sound_quality"], ["sound_quality"], False),
    ],
)
def test_cleaning_rates_the_sound_only_where_the_settings_do(
    db: Session, rater: FakeEngine, sent: list, steps: Any, kept_off: Any, rates: bool
) -> None:
    analysis_defaults.save(db, AnalysisSettings(steps=steps, engine_steps_off=kept_off))
    parent, child = original(db), original(db)
    quality_repo.upsert(db, parent.id, factories.run(db, parent, ModelTask.quality).id, SPEECH)
    _queue_quality(db, child.id, parent.id)
    db.commit()
    chains = db.scalars(select(Job).where(Job.kind == JobKind.analyze).order_by(Job.id)).all()
    found = {j.recording_id: j.params["steps"] for j in chains}
    also = ["sound_quality"] * rates
    assert found[child.id] == ["vad", *also, "quality"]
    assert found.get(parent.id) == (also or None), "its speech is scored already"


def test_cleaning_works_where_no_engine_is_set_up(
    db: Session, sent: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The step is refused there, which would cost the cleaned file."""
    monkeypatch.setattr(work.get_settings(), "engine_url", "")
    analysis_defaults.save(db, AnalysisSettings(steps=["vad", "sound_quality"]))
    parent, child = original(db), original(db)
    _queue_quality(db, child.id, parent.id)
    db.commit()
    chains = db.scalars(select(Job).where(Job.kind == JobKind.analyze)).all()
    assert [j.params["steps"] for j in chains] == [["vad", "quality"]] * 2
