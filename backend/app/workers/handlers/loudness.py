"""How loud a recording is, asked of the engine once an analysis has its results: what plays or exports it at
an even level needs that and no sample of it changed."""

from __future__ import annotations

import logging
import math
from typing import Final

from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.engine.errors import EngineError
from app.engine.source import source_for
from app.repositories import loudness as repo
from app.workers.context import JobContext

log = logging.getLogger(__name__)

FEATURE: Final = "media.loudness"
# The engine only decodes the file for this, faster than a hundred times its length.
DEADLINE_S: Final = 600
# This side waits a little longer than the engine works.
ANSWER_S: Final = 30


def measure_loudness(ctx: JobContext, client: EngineClient) -> None:
    """Store it, unless it is known. An engine that does not answer or refuses is a line in the log: the
    analysis has its results, and the next one asks again. A cancel ends the call, as everywhere."""
    rec = ctx.require_recording()
    with ctx.session() as db:
        if repo.is_known(db, rec.id):
            return
    request = pb.LoudnessRequest(
        file_ref=str(rec.public_id), source=source_for(rec.file_key()), deadline_s=DEADLINE_S
    )
    try:
        if not client.offers(FEATURE):
            return
        # No progress to tell: the analysis is as good as done.
        found = client.loudness(
            request, on_tick=lambda: ctx.progress(1.0), timeout_s=DEADLINE_S + ANSWER_S
        )
    except EngineError as exc:
        log.warning("job %s: its loudness is not known: %s", ctx.public_id, exc)
        return
    integrated = found.integrated_lufs if found.HasField("integrated_lufs") else None
    peak = found.true_peak_dbtp if found.HasField("true_peak_dbtp") else None
    if not all(v is None or math.isfinite(v) for v in (integrated, peak)):
        log.warning("job %s: the engine's loudness is no number", ctx.public_id)
        return
    with ctx.session() as db:
        ctx.lock_running(db)
        repo.add(
            db,
            rec.id,
            integrated_lufs=integrated,
            true_peak_dbtp=peak,
            peaks_dbtp=found.peaks_dbtp,
        )
