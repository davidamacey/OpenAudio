"""How loud a recording is: asked for after an analysis, stored once, and never in the way of one."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import grpc
import pytest
from alembic import command
from sqlalchemy.orm import Session

from app.db.enums import JobStatus, ModelTask
from app.db.models import Job, Recording, RecordingLoudness
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.workers import context
from app.workers.handlers import loudness
from tests.db.conftest import alembic_config
from tests.db.old_database import database_at
from tests.db.understand_job import DOG, job, run_it, runs, spoken
from tests.engine.analysis_samples import always, answer, report
from tests.engine.fake_engine import FakeEngine, refuse

pytestmark = pytest.mark.db
Make = Callable[[], Session]
PEAKS = bytes([256 - 20, 256 - 3, 128])  # -20, -3, silence


@pytest.fixture
def db(committed: Make) -> Session:
    return committed()


@pytest.fixture(autouse=True)
def loud(ai: FakeEngine, sent: list) -> FakeEngine:
    ai.features.append("media.loudness")
    found = pb.Analysis(slots=[report("events")], events=[DOG])
    ai.on("Submit", always(answer(found)))
    ai.on(
        "Loudness",
        lambda *_: pb.LoudnessResponse(
            integrated_lufs=-23.4, true_peak_dbtp=-3.1, peaks_dbtp=PEAKS
        ),
    )
    return ai


def asked(ai: FakeEngine) -> list[pb.LoudnessRequest]:
    return [r for r in ai.requests if isinstance(r, pb.LoudnessRequest)]


def analysed(db: Session, rec: Recording) -> Job:
    return run_it(db, job(db, rec, ["events"]))


def test_an_analysis_is_followed_by_the_loudness(db: Session, loud: FakeEngine) -> None:
    rec = spoken(db)
    assert analysed(db, rec).status == JobStatus.succeeded
    stored = db.get_one(RecordingLoudness, rec.id)
    assert (stored.integrated_lufs, stored.true_peak_dbtp) == (-23.4, -3.1)
    assert stored.peaks_dbtp == PEAKS
    [request] = asked(loud)
    assert request.file_ref == str(rec.public_id)
    assert request.source.scratch_path.endswith("original.mp3"), "the file as it came, not a copy"
    analysed(db, rec)
    assert len(asked(loud)) == 1, "its audio never changes"


def test_silence_has_no_loudness_but_is_known(db: Session, loud: FakeEngine) -> None:
    loud.on("Loudness", lambda *_: pb.LoudnessResponse(peaks_dbtp=b"\x80"))
    rec = spoken(db)
    analysed(db, rec)
    stored = db.get_one(RecordingLoudness, rec.id)
    assert (stored.integrated_lufs, stored.true_peak_dbtp) == (None, None)


def _refused(_request: Any, context: grpc.ServicerContext) -> pb.LoudnessResponse:
    refuse(context, grpc.StatusCode.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=5)
    return pb.LoudnessResponse()


@pytest.mark.parametrize(
    "bad", [_refused, lambda *_: pb.LoudnessResponse(integrated_lufs=float("nan"))]
)
def test_a_failure_never_fails_the_analysis(
    db: Session,
    loud: FakeEngine,
    bad: Any,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(loudness, "BUSY_FOR_S", 0)
    good = loud.answers["Loudness"]
    loud.on("Loudness", bad)
    rec = spoken(db)
    row = analysed(db, rec)
    assert row.status == JobStatus.succeeded and row.error is None
    assert len(runs(db, rec, ModelTask.events)) == 1
    assert db.get(RecordingLoudness, rec.id) is None
    assert "loudness" in caplog.text and rec.name not in caplog.text
    loud.on("Loudness", good)
    analysed(db, rec)
    assert db.get(RecordingLoudness, rec.id) is not None, "the next analysis asks again"


def test_an_engine_without_it_is_not_asked(db: Session, loud: FakeEngine) -> None:
    loud.features.remove("media.loudness")
    assert analysed(db, spoken(db)).status == JobStatus.succeeded
    assert asked(loud) == []


def test_an_analysis_without_a_result_is_not_followed(db: Session, loud: FakeEngine) -> None:
    nothing = pb.Analysis(slots=[report("events", "SKIPPED", "timeout")])
    loud.on("Submit", always(answer(nothing)))
    assert analysed(db, spoken(db)).status == JobStatus.skipped
    assert asked(loud) == []


def test_a_worker_that_died_before_it_asks_for_the_loudness_only(
    db: Session, loud: FakeEngine
) -> None:
    rec = spoken(db)
    row = analysed(db, rec)
    db.delete(db.get_one(RecordingLoudness, rec.id))
    row.status = JobStatus.queued
    db.commit()
    assert run_it(db, row).status == JobStatus.succeeded
    assert db.get(RecordingLoudness, rec.id) is not None
    assert len([r for r in loud.requests if isinstance(r, pb.SubmitRequest)]) == 1


def test_a_cancel_ends_the_call_and_keeps_the_results(
    db: Session, loud: FakeEngine, committed: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = spoken(db)
    row = job(db, rec, ["events"])
    monkeypatch.setattr(context, "PROGRESS_EVERY_S", 0.0)
    loud.stream_ended.clear()

    def works(_request: Any, context: grpc.ServicerContext) -> pb.LoudnessResponse:
        loud.stream_ended.clear()  # that was the analysis
        context.add_callback(loud.stream_ended.set)
        user = committed()
        flow.cancel(user, user.get_one(Job, row.id))
        user.commit()
        assert loud.stream_ended.wait(30)
        return pb.LoudnessResponse()

    loud.on("Loudness", works)
    assert run_it(db, row).status == JobStatus.cancelled
    assert loud.stream_ended.wait(5)
    assert db.get(RecordingLoudness, rec.id) is None
    assert len(runs(db, rec, ModelTask.events)) == 1


def test_it_goes_with_its_recording(db: Session) -> None:
    rec = spoken(db)
    analysed(db, rec)
    rec_id = rec.id
    db.delete(rec)
    db.commit()
    assert db.get(RecordingLoudness, rec_id) is None


def test_the_way_back_drops_what_was_measured_and_nothing_else(database_url: str) -> None:
    before, here = "0007_engine_speech", "0008_recording_loudness"
    with database_at(database_url, before) as old:
        rec = old.recording()
        old.upgrade(here)
        measured = "SELECT count(*) FROM recording_loudness"
        assert old.one(measured) == 0, "nothing is measured by an upgrade"
        old.one(
            "INSERT INTO recording_loudness (recording_id, integrated_lufs, peaks_dbtp) "
            "VALUES (:rec, -23, '\\x80') RETURNING recording_id",
            rec=rec,
        )
        command.downgrade(alembic_config(database_url), before)
        there = "SELECT count(*) FROM pg_class WHERE relname LIKE '%recording_loudness%'"
        assert old.one(there) == 0
        assert old.all("SELECT id FROM recordings") == [rec]
        old.upgrade(here)
        assert old.one(measured) == 0
