"""What the tests of the engine's analysis job share: a recording, the job, and what is stored of it."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.enums import JobKind, Layer, ModelTask, RequestedVia, Source
from app.db.models import AnalysisRun, Annotation, Job, Recording
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.ml.runtime import Diarization, Turn
from app.repositories import analysis as repo
from app.schemas.recordings import AnalyzeOptions
from app.workers.context import execute
from app.workers.handlers.speech_write import write_diarization
from app.workers.tasks import load_handler
from tests.db import factories
from tests.engine.analysis_samples import event_table, report, scores
from tests.engine.fake_engine import FakeEngine

DOG = pb.SoundEvent(label="Dog", start_s=1, end_s=2, score=0.8)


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


def job(
    db: Session,
    rec: Recording,
    steps: list[str],
    parent: Job | None = None,
    event_threshold: float | None = 0.4,
) -> Job:
    options = AnalyzeOptions(event_threshold=event_threshold)
    row = flow.create(
        db,
        JobKind.understand,
        {"steps": steps, "options": options.model_dump()},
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


@contextmanager
def meanwhile(watcher: Session, call: Callable[[], object]) -> Iterator[None]:
    """`call` on another connection, which waits for a lock this side holds. The body runs once it waits,
    and has to let go of the lock; what the call raised is raised after it."""
    other = ThreadPoolExecutor(1)
    try:
        done = other.submit(call)
        until(lambda: lock_waiters(watcher) == 1 or done.done(), "the other side did not wait")
        if done.done():
            raise AssertionError(f"the other side did not wait: {done.exception()!r}")
        yield
        done.result(60)
    finally:
        other.shutdown(wait=False)  # after a failure here it still waits: the fixture ends that
