"""Made-up engine answers for the tests of the analysis job. The numbers stand here, not in the code."""

from __future__ import annotations

import struct
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from app.engine._gen import engine_pb2 as pb

LABELS_527 = [f"class {i}" for i in range(527)]
MODEL = {
    "id": "made-up-set",
    "repository": "made/up",
    "revision": "abc123",
    "license": "mit",
    "licence_use": "any",
    "device": "cuda",
    "precision": "fp16",
    "rules_version": "events-1",
}


def report(slot: str, state: str = "DONE", reason: str = "", **more: Any) -> pb.AnalysisSlotReport:
    if state in ("DONE", "PARTIAL"):
        more.setdefault("model", pb.AnalysisModel(**{**MODEL, "id": f"set-{slot}"}))
    value = pb.AnalysisSlotState.Value(f"ANALYSIS_SLOT_STATE_{state}")
    return pb.AnalysisSlotReport(slot=slot, state=value, reason=reason, **more)


def event_table(windows: int = 3) -> pb.ScoreTable:
    numbers = [(i % 97) / 97 for i in range(windows * 527)]
    return pb.ScoreTable(
        slot="events",
        labels=LABELS_527,
        start_s=[float(i) for i in range(windows)],
        window_s=1.0,
        encoding=pb.TABLE_ENCODING_F32LE,
        values=struct.pack(f"<{len(numbers)}f", *numbers),
    )


def scores(**values: float) -> list[pb.LabelScore]:
    return [pb.LabelScore(label=label, score=score) for label, score in values.items()]


def answer(analysis: pb.Analysis) -> list[pb.JobEvent]:
    done = pb.JobResult(analysis=analysis, provenance=pb.Provenance(engine_version="9.9.9"))
    progress = pb.Progress(stage=pb.PROGRESS_STAGE_ANALYSE, fraction=0.5)
    return [pb.JobEvent(progress=progress), pb.JobEvent(result=done)]


def always(events: Sequence[pb.JobEvent]) -> Callable[[Any, Any], Iterator[pb.JobEvent]]:
    return lambda _request, _context: iter(events)
