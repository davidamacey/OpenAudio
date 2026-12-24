"""What the tests of the engine's analysis job share: a recording, the job, and what is stored of it."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.enums import JobKind, Layer, ModelTask, RequestedVia, Source
from app.db.models import AnalysisRun, Annotation, Job, Recording
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.repositories import analysis as repo
from app.schemas.recordings import AnalyzeOptions
from app.workers.context import execute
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
