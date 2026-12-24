"""One engine job for several steps, through the worker's own path: a real database, a real channel to the
fake engine, and files in a folder of the test."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import grpc
import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.enums import JobKind, JobStatus, Layer, ModelTask, RequestedVia, RunStatus, Source
from app.db.models import AnalysisRun, Annotation, Job, ModelVersion, Recording
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.jobs import claims, flow
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.schemas.recordings import AnalyzeOptions
from app.services import engine_steps, work
from app.storage.local import LocalStorage
from app.storage.scores import read_scores
from app.workers import context
from app.workers.context import execute
from app.workers.handlers import understand
from app.workers.tasks import load_handler
from tests.db import factories
from tests.engine.analysis_samples import always, answer, event_table, report, scores
from tests.engine.fake_engine import SECRET, FakeEngine, refuse, serving

pytestmark = pytest.mark.db

Make = Callable[[], Session]
OFFERED = ["jobs.analysis.events", "jobs.analysis.affect", "jobs.analysis.noise"]
DOG = pb.SoundEvent(label="Dog", start_s=1, end_s=2, score=0.8)


@pytest.fixture
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "media"
    monkeypatch.setattr(get_settings(), "media_dir", folder)
    monkeypatch.setattr(get_settings(), "scratch_dir", tmp_path / "scratch")
    monkeypatch.setattr(context, "get_storage", lambda: LocalStorage(folder))
    monkeypatch.setattr(claims, "record", lambda _queue: None)
    return folder


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, media: Path) -> Iterator[FakeEngine]:
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    fake = FakeEngine()
    fake.features = [*OFFERED]
    with serving(fake) as target:
        client = EngineClient(target, secret, tick_s=0.01)
        monkeypatch.setattr(understand, "get_client", lambda: client)
        yield fake
        client.close()


@pytest.fixture
def db(committed: Make) -> Session:
    return committed()


def submitted(ai: FakeEngine) -> list[pb.SubmitRequest]:
    return [r for r in ai.requests if isinstance(r, pb.SubmitRequest)]


def spoken(db: Session, **kw: Any) -> Recording:
    """A recording whose diarization found two turns."""
    rec = factories.recording(db, original_key="recordings/x/original.mp3", **kw)
    run = factories.run(db, rec, ModelTask.diarization)
    repo.make_current(db, run.id)
    for start, name in ((0.0, "SPEAKER_00"), (6.0, "SPEAKER_01")):
        speaker = factories.speaker(db, rec, run, name, None)
        factories.annotation(
            db,
            rec,
            start,
            start + 6.0,
            layer=Layer.speaker,
            source=Source.model,
            run_id=run.id,
            speaker_id=speaker.id,
        )
    db.commit()
    return rec


def job(db: Session, rec: Recording, steps: list[str], parent: Job | None = None) -> Job:
    row = flow.create(
        db,
        JobKind.understand,
        {"steps": steps, "options": AnalyzeOptions(event_threshold=0.4).model_dump()},
        via=RequestedVia.ui,
        recording_id=rec.id,
        parent=parent,
    )
    db.commit()
    return row


def run_it(db: Session, row: Job) -> Job:
    execute(row.id, load_handler(row.kind))
    db.expire_all()
    db.refresh(row)
    return row


def runs(db: Session, rec: Recording, kind: ModelTask) -> list[AnalysisRun]:
    return list(
        db.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.recording_id == rec.id, AnalysisRun.kind == kind)
            .order_by(AnalysisRun.id)
        )
    )


def labels(db: Session, rec: Recording, layer: Layer) -> list[str | None]:
    return list(
        db.scalars(
            select(Annotation.label)
            .where(Annotation.recording_id == rec.id, Annotation.layer == layer)
            .order_by(Annotation.start_s)
        )
    )


def files(media: Path) -> list[Path]:
    return sorted(p for p in media.rglob("*") if p.is_file())


def heard(*events: pb.SoundEvent, mood: str = "happy") -> pb.Analysis:
    """Events with their table, the mood of the second turn, and the noise."""
    turn = pb.TurnVoice(id="t1", start_s=6, end_s=12, affect=scores(**{mood: 0.7, "arousal": 0.9}))
    return pb.Analysis(
        slots=[report("events"), report("affect"), report("noise")],
        events=events or [DOG],
        scores=[event_table()],
        turns=[turn],
        noise=pb.NoiseReport(background_db=-50, speech_over_noise_db=20),
    )


def test_one_job_writes_a_run_for_every_slot(db: Session, ai: FakeEngine, sent: list) -> None:
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    row = run_it(db, job(db, rec, ["events", "emotion", "noise"]))
    assert row.status == JobStatus.succeeded, row.error
    assert len(submitted(ai)) == 1
    for kind, slot in (("events", "events"), ("emotion", "affect"), ("noise", "noise")):
        [run] = runs(db, rec, ModelTask(kind))
        assert (run.slot, run.slot_state, run.slot_reason) == (slot, "done", None)
        assert (run.is_current, run.status) == (True, RunStatus.succeeded)
        assert run.engine_version == "9.9.9" and run.job_id == row.id
        version = db.get(ModelVersion, run.model_version_id)
        assert version is not None
        assert (version.model_key, version.revision) == (f"set-{slot}", "abc123")
        assert (version.licence, version.licence_use) == ("mit", "any")
    assert runs(db, rec, ModelTask.events)[0].params["event_threshold"] == 0.4
    assert runs(db, rec, ModelTask.noise)[0].params["noise"]["background_db"] == -50
    assert labels(db, rec, Layer.event) == ["Dog"]
    mood = db.scalars(select(Annotation).where(Annotation.layer == Layer.emotion)).one()
    turn = db.scalars(select(Annotation).where(Annotation.start_s == 6.0)).all()
    assert mood.label == "happy" and {a.speaker_id for a in turn} == {mood.speaker_id}
    assert "Tagged 1 sound events (mostly Dog)." in (row.summary or "")


def test_527_scores_round_trip(db: Session, ai: FakeEngine, media: Path, sent: list) -> None:
    """The numbers on disk are the bytes the engine sent."""
    rec = spoken(db)
    table = event_table(windows=40)
    ai.on("Submit", always(answer(pb.Analysis(slots=[report("events")], scores=[table]))))
    assert run_it(db, job(db, rec, ["events"])).status == JobStatus.succeeded
    [path] = files(media)
    assert path.read_bytes().startswith(table.values) and len(table.values) == 40 * 527 * 4
    stored = run_scores.of_current(db, rec.id, ModelTask.events)
    assert stored is not None and stored.labels == list(table.labels)
    starts, values = read_scores(LocalStorage(media), stored)
    assert starts.tolist() == [float(i) for i in range(40)]
    assert values.shape == (40, 527)
    assert values[1, 0] == np.float32((527 % 97) / 97)


def test_skipped_slot_keeps_the_old_result(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    run_it(db, job(db, rec, ["events", "emotion", "noise"]))
    before = files(media)
    second = heard(mood="sad")
    second.slots[0].CopyFrom(report("events", "SKIPPED", "no_room"))
    del second.events[:], second.scores[:]
    ai.on("Submit", always(answer(second)))
    row = run_it(db, job(db, rec, ["events", "emotion", "noise"]))
    assert row.status == JobStatus.succeeded
    old, new = runs(db, rec, ModelTask.events)
    assert old.is_current and not new.is_current
    assert (new.slot_state, new.slot_reason, new.status) == ("skipped", "no_room", RunStatus.failed)
    assert new.model_version_id is None
    assert labels(db, rec, Layer.event) == ["Dog"] and files(media) == before
    assert labels(db, rec, Layer.emotion) == ["sad"], "the other slots are new"
    assert "No events result: there was no room for its model" in (row.summary or "")


def test_a_job_fails_only_when_no_slot_has_a_result(
    db: Session, ai: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    skipped = pb.Analysis(slots=[report("events", "FAILED", "load_failed")])
    ai.on("Submit", always(answer(skipped)))
    row = run_it(db, job(db, rec, ["events"]))
    assert row.status == JobStatus.failed and "could not be loaded" in (row.error or "")
    assert [r.slot_reason for r in runs(db, rec, ModelTask.events)] == ["load_failed"]


def test_events_without_their_table_are_still_events(
    db: Session, ai: FakeEngine, media: Path, sent: list
) -> None:
    """A recording of a few hours: 527 scores a second pass what the engine returns."""
    rec = spoken(db)
    long = pb.Analysis(slots=[report("events", "PARTIAL", "result_too_large")], events=[DOG])
    ai.on("Submit", always(answer(long)))
    row = run_it(db, job(db, rec, ["events"]))
    assert row.status == JobStatus.succeeded and "too long to keep the score" in (row.summary or "")
    [run] = runs(db, rec, ModelTask.events)
    assert run.is_current and (run.slot_state, run.slot_reason) == ("partial", "result_too_large")
    assert labels(db, rec, Layer.event) == ["Dog"] and files(media) == []
    assert run_scores.of_current(db, rec.id, ModelTask.events) is None


def test_all_or_nothing(
    db: Session, ai: FakeEngine, media: Path, sent: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The last of three slots cannot be written: the first two are not there either, nor is a file."""
    rec = spoken(db)
    real = repo.make_current

    def fails_for_noise(session: Session, run_id: int) -> list[str]:
        run = session.get(AnalysisRun, run_id)
        if run is not None and run.kind == ModelTask.noise:
            raise RuntimeError("planted")
        return real(session, run_id)

    monkeypatch.setattr(repo, "make_current", fails_for_noise)
    ai.on("Submit", always(answer(heard())))
    row = run_it(db, job(db, rec, ["events", "emotion", "noise"]))
    assert row.status == JobStatus.failed and "planted" in (row.error or "")
    for kind in (ModelTask.events, ModelTask.emotion, ModelTask.noise):
        assert runs(db, rec, kind) == []
    assert labels(db, rec, Layer.event) == [] and files(media) == []


@pytest.mark.parametrize("arrived", [True, False], ids=["committed", "not committed"])
def test_a_commit_whose_answer_was_lost(
    db: Session,
    ai: FakeEngine,
    media: Path,
    sent: list,
    monkeypatch: pytest.MonkeyPatch,
    arrived: bool,
) -> None:
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    run_it(db, job(db, rec, ["events"]))
    [first] = files(media)
    row = job(db, rec, ["events"])
    commit, make_current = Session.commit, repo.make_current
    armed: list[bool] = []

    def last_write(session: Session, run_id: int) -> list[str]:
        armed.append(True)
        return make_current(session, run_id)

    def lost(session: Session) -> None:
        if not armed:
            commit(session)
            return
        armed.clear()
        commit(session) if arrived else session.rollback()
        raise OperationalError("COMMIT", {}, Exception("connection lost"))

    monkeypatch.setattr(repo, "make_current", last_write)
    monkeypatch.setattr(Session, "commit", lost)
    run_it(db, row)
    left = files(media)
    current = run_scores.of_current(db, rec.id, ModelTask.events)
    assert current is not None
    assert [f.name for f in left] == [Path(current.storage_key).name], "only the current run's file"
    assert (left != [first]) == arrived
    assert row.status == (JobStatus.succeeded if arrived else JobStatus.failed)


def test_when_the_outcome_cannot_be_told_the_file_stays(
    db: Session, ai: FakeEngine, media: Path, sent: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))

    def down(*_: Any) -> Any:
        raise OperationalError("SELECT", {}, Exception("no database"))

    monkeypatch.setattr(repo, "make_current", down)
    monkeypatch.setattr(repo, "run_exists", down)
    assert run_it(db, job(db, rec, ["events"])).status == JobStatus.failed
    assert len(files(media)) == 1, "a file too many costs space, one too few a result"


def test_edited_annotations_stay(db: Session, ai: FakeEngine, sent: list) -> None:
    rec = spoken(db)
    ai.on("Submit", always(answer(heard())))
    run_it(db, job(db, rec, ["events"]))
    mine = db.scalars(select(Annotation).where(Annotation.layer == Layer.event)).one()
    mine.label, mine.source = "My dog", Source.model_edited
    db.commit()
    cat = pb.SoundEvent(label="Cat", start_s=3, end_s=4, score=0.9)
    ai.on("Submit", always(answer(heard(cat))))
    run_it(db, job(db, rec, ["events"]))
    assert labels(db, rec, Layer.event) == ["My dog", "Cat"]


@pytest.mark.parametrize(
    ("keys", "path"),
    [
        ({"original_key": "recordings/x/original.mp3"}, "recordings/x/original.mp3"),
        ({"original_key": None}, "recordings/x/canonical.flac"),
    ],
)
def test_a_derived_recording_has_a_source(
    db: Session, ai: FakeEngine, sent: list, keys: dict[str, Any], path: str
) -> None:
    rec = factories.recording(db, **keys)
    db.commit()
    ai.on("Submit", always(answer(pb.Analysis(slots=[report("events")]))))
    assert run_it(db, job(db, rec, ["events"])).status == JobStatus.succeeded
    assert submitted(ai)[0].source.scratch_path.endswith(f"/media/{path}")


def test_redelivery_uses_the_same_id(db: Session, ai: FakeEngine, sent: list) -> None:
    """The engine broke: the second try finds its job again. A job made anew is another one."""
    rec = spoken(db)
    row = job(db, rec, ["events"])

    def broken(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        context.abort(grpc.StatusCode.UNAVAILABLE, "gone")
        yield pb.JobEvent()

    ai.on("Submit", broken)
    assert run_it(db, row).status == JobStatus.queued
    assert ai.cancelled_jobs == [], "it may still be at work there"
    ai.on("Submit", always(answer(heard())))
    assert run_it(db, row).status == JobStatus.succeeded
    other = run_it(db, job(db, rec, ["events"]))
    ids = [r.job_id for r in submitted(ai)]
    assert ids == [str(row.public_id), str(row.public_id), str(other.public_id)]


def test_an_engine_that_stays_broken_fails_the_job(db: Session, ai: FakeEngine, sent: list) -> None:
    rec = spoken(db)
    row = job(db, rec, ["events"])
    ai.on("Submit", always([]))  # the stream ends without a result
    assert run_it(db, row).status == JobStatus.queued
    assert run_it(db, row).status == JobStatus.failed
    assert "cannot be reached" in (row.error or "")
    assert ai.cancelled_jobs == [str(row.public_id)], "given up: the engine may stop"


def test_busy_waits_and_runs(db: Session, ai: FakeEngine, sent: list) -> None:
    rec = spoken(db)
    chain = work.build_analyze_chain(
        db,
        rec.id,
        ["diarization", "events", "features"],
        AnalyzeOptions(),
        via=RequestedVia.ui,
        offered=frozenset({"events"}),
    )
    first, row, last = work.flow.jobs_repo.children(db, chain.id)
    flow.finish(db, first, JobStatus.succeeded)
    chain.status = JobStatus.running
    flow.enqueue(db, row)
    db.commit()

    def full(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        refuse(context, grpc.StatusCode.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=2.0)
        yield pb.JobEvent()

    ai.on("Submit", full)
    for _ in range(3):
        assert run_it(db, row).status == JobStatus.queued
    assert (row.deliveries, row.error) == (0, None)
    assert chain.status == JobStatus.running and last.celery_id is None
    ai.on("Submit", always(answer(heard())))
    assert run_it(db, row).status == JobStatus.succeeded
    assert sent[-1][0] == "openaudio.features", "the chain goes on"


def test_a_refusal_is_the_users_to_read(db: Session, ai: FakeEngine, sent: list) -> None:
    rec = spoken(db)

    def no(_request: Any, context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        refuse(
            context, grpc.StatusCode.INVALID_ARGUMENT, "MEDIA_UNREADABLE", message="/secret/path"
        )
        yield pb.JobEvent()

    ai.on("Submit", no)
    row = run_it(db, job(db, rec, ["events"]))
    assert row.status == JobStatus.failed
    assert "the engine cannot read this recording" in (row.error or "")
    assert "/secret/path" not in (row.error or "")


def test_cancel_frees_the_engine(
    db: Session, ai: FakeEngine, sent: list, committed: Make, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = spoken(db)
    row = job(db, rec, ["events"])
    monkeypatch.setattr(context, "PROGRESS_EVERY_S", 0.0)

    def works(_request: Any, _context: grpc.ServicerContext) -> Iterator[pb.JobEvent]:
        user = committed()
        flow.cancel(user, user.get_one(Job, row.id))
        user.commit()
        progress = pb.Progress(stage=pb.PROGRESS_STAGE_ANALYSE, fraction=0.1)
        while not ai.stream_ended.wait(0.01):
            yield pb.JobEvent(progress=progress)

    ai.on("Submit", works)
    assert run_it(db, row).status == JobStatus.cancelled
    assert ai.cancelled_jobs == [str(row.public_id)]
    assert runs(db, rec, ModelTask.events) == []


def test_a_slot_the_engine_no_longer_offers_is_said_and_the_rest_runs(
    db: Session, ai: FakeEngine, sent: list
) -> None:
    rec = spoken(db)
    ai.features = ["jobs.analysis.events"]
    ai.on("Submit", always(answer(pb.Analysis(slots=[report("events")], events=[DOG]))))
    row = run_it(db, job(db, rec, ["events", "emotion"]))
    assert row.status == JobStatus.succeeded
    assert not submitted(ai)[0].analysis.affect
    [run] = runs(db, rec, ModelTask.emotion)
    assert (run.slot_state, run.slot_reason, run.is_current) == ("skipped", "not_offered", False)


def test_a_recording_without_speech(db: Session, ai: FakeEngine, sent: list) -> None:
    """Looked for and not there: nothing for emotion, and the rest runs."""
    rec = factories.recording(db)
    repo.make_current(db, factories.run(db, rec, ModelTask.vad).id)
    db.commit()
    ai.on("Submit", always(answer(pb.Analysis(slots=[report("noise")]))))
    row = run_it(db, job(db, rec, ["emotion", "noise"]))
    assert row.status == JobStatus.succeeded
    assert "No speech in this recording, so nothing for emotion." in (row.summary or "")
    assert runs(db, rec, ModelTask.emotion) == []
    assert run_it(db, job(db, rec, ["emotion"])).status == JobStatus.succeeded
    assert len(submitted(ai)) == 1


def test_speech_that_nobody_looked_for_is_not_assumed_missing(
    db: Session, ai: FakeEngine, sent: list
) -> None:
    rec = factories.recording(db)
    db.commit()
    row = run_it(db, job(db, rec, ["emotion"]))
    assert row.status == JobStatus.failed and "speech detection first" in (row.error or "")
    assert submitted(ai) == []


def test_a_retry_starts_its_own_wait(
    db: Session, sent: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.services import jobs as jobs_service

    monkeypatch.setattr(engine_steps, "offered", lambda: engine_steps.NONE)
    rec = spoken(db)
    old = job(db, rec, ["events"])
    old.params = {**old.params, "first_try_at": "2026-01-01T00:00:00Z"}
    old.status = JobStatus.failed
    db.commit()
    new = jobs_service.retry_job(db, old.public_id)
    assert new.params["first_try_at"] is None and new.params["steps"] == ["events"]
