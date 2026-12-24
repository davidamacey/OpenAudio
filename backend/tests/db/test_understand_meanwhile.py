"""An engine job takes minutes to hours: what is changed, broken or asked for twice meanwhile."""

from __future__ import annotations

import struct
import threading
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import grpc
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.enums import JobStatus, Layer, ModelTask, RunStatus
from app.db.models import AnalysisRun, Annotation, Job, Recording, Speaker
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.ml.runtime import Diarization, Turn
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.schemas.speakers import SpeakerMerge
from app.services import speakers as speakers_service
from app.storage.local import LocalStorage
from app.storage.scores import read_scores, write_scores
from app.workers.context import execute
from app.workers.handlers import understand
from app.workers.handlers.analysis import write_diarization
from app.workers.tasks import load_handler
from tests.db import factories
from tests.db.understand_job import DOG, files, heard, job, labels, run_it, runs, spoken, submitted
from tests.engine.analysis_samples import always, answer, event_table, report, scores
from tests.engine.fake_engine import FakeEngine, refuse

pytestmark = pytest.mark.db

Make = Callable[[], Session]
Code = grpc.StatusCode


@pytest.fixture
def db(committed: Make) -> Session:
    return committed()


def moods(db: Session, rec: Recording) -> list[Annotation]:
    db.expire_all()
    return list(
        db.scalars(
            select(Annotation)
            .where(Annotation.recording_id == rec.id, Annotation.layer == Layer.emotion)
            .order_by(Annotation.start_s)
        )
    )


def speakers(db: Session, rec: Recording) -> dict[str, Speaker]:
    found = db.scalars(select(Speaker).where(Speaker.recording_id == rec.id))
    return {s.local_label: s for s in found}


def after(change: Callable[[], object], analysis: pb.Analysis) -> Any:
    """An engine that answers once `change` has happened."""

    def script(_request: Any, _context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        change()
        yield from answer(analysis)

    return script


def diarize(session: Session, rec_id: int, *turns: Turn) -> None:
    """A newer diarization, as its job stores it."""
    repo.lock_recording(session, rec_id)
    run = factories.run(session, session.get_one(Recording, rec_id), ModelTask.diarization)
    voices = {t.speaker: factories.unit(i) for i, t in enumerate(turns)}
    write_diarization(session, rec_id, run.id, Diarization(list(turns), [], voices))
    repo.make_current(session, run.id)


def lock_waiters(db: Session) -> int:
    found = db.scalar(
        text(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND wait_event_type = 'Lock'"
        )
    )
    db.rollback()
    return int(found or 0)


def until(condition: Callable[[], bool], what: str) -> None:
    deadline = time.monotonic() + 30
    while not condition():
        assert time.monotonic() < deadline, what
        time.sleep(0.01)


# --- speakers and turns ---------------------------------------------------------------------------


def test_speakers_merged_meanwhile_cost_no_result(
    db: Session, ai: FakeEngine, sent: list, committed: Make
) -> None:
    """The mark of the second turn was asked for a speaker who is no more."""
    rec = spoken(db)
    first, second = (speakers(db, rec)[f"SPEAKER_0{i}"].public_id for i in (0, 1))
    db.commit()

    def merge() -> None:
        user = committed()
        speakers_service.merge_speakers(user, SpeakerMerge(source_ids=[second], target_id=first))
        user.commit()

    ai.on("Submit", after(merge, heard()))
    row = run_it(db, job(db, rec, ["events", "emotion", "noise"]))
    assert row.status == JobStatus.succeeded, row.error
    [mood] = moods(db, rec)
    assert mood.speaker_id == speakers(db, rec)["SPEAKER_00"].id
    assert labels(db, rec, Layer.event) == ["Dog"]


def test_a_newer_diarization_gives_the_speakers(
    db: Session, ai: FakeEngine, sent: list, committed: Make
) -> None:
    rec = spoken(db)

    def again() -> None:
        user = committed()
        diarize(user, rec.id, Turn(0.0, 5.0, "NEW_A"), Turn(5.0, 12.0, "NEW_B"))
        user.commit()

    ai.on("Submit", after(again, heard()))
    assert run_it(db, job(db, rec, ["emotion"])).status == JobStatus.succeeded
    [mood] = moods(db, rec)
    assert mood.speaker_id == speakers(db, rec)["NEW_B"].id


def test_a_diarization_that_ends_at_the_same_time_does_not_deadlock(
    db: Session, ai: FakeEngine, sent: list, committed: Make
) -> None:
    """It moves the marks of the emotion run this job retires. It holds the recording while this job wants
    to write: this one waits, then reads the turns it left."""
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    assert run_it(db, job(db, rec, ["emotion"])).status == JobStatus.succeeded
    other = committed()
    repo.lock_recording(other, rec.id)
    row_id = job(db, rec, ["emotion"]).id
    ai.on("Submit", always(answer(heard(mood="sad"))))
    worker = threading.Thread(target=execute, args=(row_id, load_handler(_kind(db, row_id))))
    worker.start()
    try:
        until(lambda: lock_waiters(db) == 1, "the job did not wait for the recording")
        diarize(other, rec.id, Turn(0.0, 12.0, "ONLY"))
        other.commit()
    finally:
        other.close()
        worker.join(60)
    assert not worker.is_alive()
    row = db.get_one(Job, row_id, populate_existing=True)
    assert row.status == JobStatus.succeeded, row.error
    [mood] = moods(db, rec)
    assert (mood.label, mood.speaker_id) == ("sad", speakers(db, rec)["ONLY"].id)


def _kind(db: Session, job_id: int) -> Any:
    kind = db.get_one(Job, job_id).kind
    db.commit()
    return kind


def test_a_merge_waits_for_the_results_being_written(db: Session, committed: Make) -> None:
    """Else it could delete a speaker between the read of the turns and the marks that name it."""
    rec = spoken(db)
    first, second = (speakers(db, rec)[f"SPEAKER_0{i}"].public_id for i in (0, 1))
    db.commit()
    writer = committed()
    repo.lock_recording(writer, rec.id)

    def merge() -> None:
        user = committed()
        speakers_service.merge_speakers(user, SpeakerMerge(source_ids=[second], target_id=first))
        user.commit()

    user = threading.Thread(target=merge)
    user.start()
    try:
        until(lambda: lock_waiters(db) == 1, "the merge did not wait")
        assert len(speakers(db, rec)) == 2
        db.rollback()
    finally:
        writer.commit()
        user.join(60)
    assert len(speakers(db, rec)) == 1


def test_a_joined_job_keeps_its_results_when_the_turns_were_edited(
    db: Session, ai: FakeEngine, sent: list
) -> None:
    """The engine answers for the turns of the first try: `t1` is 6 to 12 s there. Now the first turn is
    gone, and `t1` names nothing."""
    rec = spoken(db)
    row = job(db, rec, ["emotion"])
    ai.on("Submit", always([]))  # the stream breaks, the job goes on
    assert run_it(db, row).status == JobStatus.queued
    first = db.scalars(
        select(Annotation).where(Annotation.recording_id == rec.id, Annotation.start_s == 0.0)
    ).one()
    db.delete(first)
    db.commit()
    ai.finish(str(row.public_id), answer(heard())[-1])
    assert run_it(db, row).status == JobStatus.succeeded
    [mood] = moods(db, rec)
    assert (mood.start_s, mood.end_s, mood.label) == (6.0, 12.0, "happy")
    assert mood.speaker_id == speakers(db, rec)["SPEAKER_01"].id


# --- the engine is away, or the job is given up ----------------------------------------------------


def away(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
    refuse(context, Code.UNAVAILABLE)
    yield pb.JobEvent()


def test_an_engine_that_is_away_is_waited_for_and_no_try_is_spent(
    db: Session, ai: FakeEngine, sent: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = spoken(db)
    row = job(db, rec, ["events"])
    ai.on("Submit", away)
    for _ in range(4):
        assert run_it(db, row).status == JobStatus.queued
    assert (row.deliveries, row.error) == (0, None)
    ai.on("Submit", always(answer(heard())))
    assert run_it(db, row).status == JobStatus.succeeded

    late = job(db, rec, ["events"])
    ai.on("Submit", away)
    assert run_it(db, late).status == JobStatus.queued
    now = flow.now()
    monkeypatch.setattr(flow, "now", lambda: now + timedelta(hours=6, seconds=1))
    assert run_it(db, late).status == JobStatus.failed, "it does not wait for ever"
    assert "cannot be reached" in (late.error or "")


@pytest.mark.parametrize("deleted", [False, True], ids=["cancelled", "recording deleted"])
def test_a_cancel_reaches_the_engine_while_the_job_waits(
    db: Session, ai: FakeEngine, sent: list, deleted: bool
) -> None:
    """The stream broke and the engine is still at work: it would hold the card for hours."""
    rec = spoken(db)
    row = job(db, rec, ["events"])
    ai.on("Submit", always([]))
    assert run_it(db, row).status == JobStatus.queued
    name = str(row.public_id)
    assert ai.jobs[name].end is None and ai.cancelled_jobs == []
    if deleted:
        flow.end_before_delete(db, [row.id])
    else:
        flow.cancel(db, row)
    assert ai.cancelled_jobs == [], "not before it is committed"
    db.commit()
    assert ai.jobs[name].end == pb.JobEvent(cancelled=pb.Cancelled())


@pytest.mark.parametrize("while_storing", [False, True], ids=["at work", "storing"])
@pytest.mark.parametrize("status", [JobStatus.cancelling, JobStatus.failed])
def test_nothing_is_written_for_a_job_that_was_ended(
    db: Session,
    ai: FakeEngine,
    media: Path,
    sent: list,
    committed: Make,
    monkeypatch: pytest.MonkeyPatch,
    status: JobStatus,
    while_storing: bool,
) -> None:
    """Cancelled or reaped while the engine works, or after the job's last look and before its rows."""
    rec = spoken(db)
    row = job(db, rec, ["events"])
    row_id = row.id
    db.commit()

    def end() -> None:
        user = committed()
        found = user.get_one(Job, row_id)
        found.status = status
        found.finished_at = flow.now() if status == JobStatus.failed else None
        user.commit()

    def store_then_end(*args: Any, **kwargs: Any) -> Any:
        stored = write_scores(*args, **kwargs)
        end()
        return stored

    if while_storing:
        monkeypatch.setattr(understand, "write_scores", store_then_end)
        ai.on("Submit", always(answer(heard())))
    else:
        ai.on("Submit", after(end, heard()))
    run_it(db, row)
    assert row.status == (JobStatus.cancelled if status == JobStatus.cancelling else status)
    assert row.summary is None
    assert runs(db, rec, ModelTask.events) == [] and files(media) == []


# --- twice ----------------------------------------------------------------------------------------


def test_a_redelivery_after_the_commit_finds_the_results(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    """The worker died between the results and the end of the job; the engine may be gone by now."""
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    row = run_it(db, job(db, rec, ["events", "emotion"]))
    summary, before = row.summary, files(media)
    row.status, row.finished_at = JobStatus.running, None
    db.commit()
    ai.jobs.clear()
    ai.on("Submit", away)
    assert run_it(db, row).status == JobStatus.succeeded, row.error
    assert len(submitted(ai)) == 1
    assert row.summary == summary and "Tagged 1 sound events" in (summary or "")
    assert len(runs(db, rec, ModelTask.events)) == 1 and files(media) == before


def test_two_jobs_at_once_leave_one_current_result(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    rec = spoken(db)
    both = threading.Barrier(2, timeout=30)
    ai.on("Submit", after(both.wait, heard()))
    rows = [job(db, rec, ["events", "emotion", "noise"]) for _ in range(2)]
    ids = [(r.id, load_handler(r.kind)) for r in rows]
    db.commit()
    workers = [threading.Thread(target=execute, args=i) for i in ids]
    for w in workers:
        w.start()
    for w in workers:
        w.join(60)
    db.expire_all()
    assert [r.status for r in rows] == [JobStatus.succeeded] * 2, [r.error for r in rows]
    for kind in (ModelTask.events, ModelTask.emotion, ModelTask.noise):
        assert sorted(r.is_current for r in runs(db, rec, kind)) == [False, True]
    assert labels(db, rec, Layer.event) == ["Dog"] and labels(db, rec, Layer.emotion) == ["happy"]
    current = run_scores.of_current(db, rec.id, ModelTask.events)
    assert current is not None
    assert [f.name for f in files(media)] == [Path(current.storage_key).name]


def test_whether_a_transaction_was_committed_is_asked_of_the_database(
    db: Session, committed: Make
) -> None:
    writer = committed()
    kept = repo.transaction_id(writer)
    assert repo.was_committed(db, kept) is None, "still at it: nobody can tell"
    db.rollback()
    writer.commit()
    assert repo.was_committed(db, kept) is True
    dropped = repo.transaction_id(writer)
    writer.rollback()
    assert repo.was_committed(db, dropped) is False


# --- a slot that is not whole ---------------------------------------------------------------------


def part(*events: pb.SoundEvent) -> pb.Analysis:
    return pb.Analysis(
        slots=[report("events", "PARTIAL", "deadline")], events=events, scores=[event_table(2)]
    )


def test_a_part_never_replaces_a_whole_result(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    run_it(db, job(db, rec, ["events"]))
    before = files(media)
    cat = pb.SoundEvent(label="Cat", start_s=3, end_s=4, score=0.9)
    ai.on("Submit", always(answer(part(cat))))
    row = run_it(db, job(db, rec, ["events"]))
    assert row.status == JobStatus.succeeded
    whole, partial = runs(db, rec, ModelTask.events)
    assert whole.is_current and not partial.is_current
    assert (partial.slot_state, partial.slot_reason) == ("partial", "deadline")
    assert partial.status == RunStatus.failed
    assert labels(db, rec, Layer.event) == ["Dog"] and files(media) == before
    assert "the earlier one stays" in (row.summary or "")
    assert row.result["steps"]["events"] == {
        "state": "partial",
        "reason": "deadline",
        "kept": False,
        "rows": 0,
    }


def test_a_part_replaces_a_part_and_a_whole_result_both(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    rec = spoken(db)
    for name in ("Cat", "Cow"):
        event = pb.SoundEvent(label=name, start_s=3, end_s=4, score=0.9)
        ai.on("Submit", always(answer(part(event))))
        run_it(db, job(db, rec, ["events"]))
        assert labels(db, rec, Layer.event) == [name]
    ai.on("Submit", always(answer(heard())))
    run_it(db, job(db, rec, ["events"]))
    assert labels(db, rec, Layer.event) == ["Dog"]
    assert [r.is_current for r in runs(db, rec, ModelTask.events)] == [False, False, True]
    assert len(files(media)) == 1


@pytest.mark.parametrize("wrong", ["span", "table", "model", "report"])
def test_one_malformed_slot_costs_the_others_nothing(
    db: Session, ai: FakeEngine, media: Path, sent: list, wrong: str
) -> None:
    rec = spoken(db)
    analysis = heard()
    if wrong == "span":
        analysis.events.add(label="Cat", start_s=4, end_s=4, score=0.9)
    elif wrong == "table":
        analysis.scores[0].values = analysis.scores[0].values[:-1]
    elif wrong == "model":
        analysis.slots[0].ClearField("model")
    else:
        del analysis.slots[0]
    ai.on("Submit", always(answer(analysis)))
    row = run_it(db, job(db, rec, ["events", "emotion", "noise"]))
    assert row.status == JobStatus.succeeded, row.error
    [events] = runs(db, rec, ModelTask.events)
    reason = "no_report" if wrong == "report" else "malformed_result"
    assert (events.slot_state, events.slot_reason, events.is_current) == ("failed", reason, False)
    assert labels(db, rec, Layer.event) == [] and files(media) == []
    assert labels(db, rec, Layer.emotion) == ["happy"]
    assert [r.is_current for r in runs(db, rec, ModelTask.noise)] == [True]


# --- the slots and tables no other test stores ----------------------------------------------------


def test_the_languages_of_a_recording_are_stored(db: Session, ai: FakeEngine, sent: list) -> None:
    rec = spoken(db)
    ai.features = ["jobs.analysis.language"]
    windows = [
        pb.LanguageWindow(start_s=start, end_s=start + 6, languages=scores(de=0.9, en=0.1))
        for start in (0, 6)
    ]
    ai.on("Submit", always(answer(pb.Analysis(slots=[report("language")], languages=windows))))
    row = run_it(db, job(db, rec, ["language"]))
    assert row.status == JobStatus.succeeded, row.error
    assert set(labels(db, rec, Layer.language)) == {"de"}
    [run] = db.scalars(
        select(AnalysisRun).where(AnalysisRun.job_id == row.id, AnalysisRun.slot == "language")
    )
    assert run.is_current and run.slot_state == "done"


def test_a_long_recording_keeps_its_highest_scores(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    rec = spoken(db, duration_s=3 * 3600.0)
    table = event_table(1)
    table.values = struct.pack("<2f", 0.9, 0.2)
    table.label_index = struct.pack("<2H", 500, 3)
    ai.on(
        "Submit",
        always(answer(pb.Analysis(slots=[report("events")], events=[DOG], scores=[table]))),
    )
    assert run_it(db, job(db, rec, ["events"])).status == JobStatus.succeeded
    [asked] = submitted(ai)
    assert asked.analysis.scores == pb.ANALYSIS_SCORES_TOP and asked.analysis.top_k > 0
    stored = run_scores.of_current(db, rec.id, ModelTask.events)
    assert stored is not None and stored.top_k == 2
    _, values, index = read_scores(LocalStorage(media), stored)
    assert index is not None
    assert [stored.labels[i] for i in index[0]] == ["class 500", "class 3"]
    assert values[0].tolist() == pytest.approx([0.9, 0.2])
