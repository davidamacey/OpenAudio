"""How loud a recording is, asked of the engine once an analysis has its results: what plays or exports it at
an even level needs that and no sample of it changed."""

from __future__ import annotations

import logging
import math
import time
from typing import Final

from app.engine._gen import engine_pb2 as pb
from app.engine.cancel import TICK_S
from app.engine.client import EngineClient
from app.engine.errors import EngineBusy, EngineError
from app.engine.source import source_for
from app.repositories import loudness as repo
from app.workers.context import JobContext

log = logging.getLogger(__name__)

FEATURE: Final = "media.loudness"
# The engine only decodes the file for this, faster than a hundred times its length.
DEADLINE_S: Final = 600
# This side waits a little longer than the engine works.
ANSWER_S: Final = 30
# How long it waits in all for an engine that has no place for background work now. The analysis is done and
# holds one of the few threads that wait for the engine, so not for long.
BUSY_FOR_S: Final = 120


def measure_loudness(ctx: JobContext, client: EngineClient) -> None:
    """Store it, unless it is known. An engine that does not answer, refuses or stays busy is a line in the
    log: the analysis has its results, and the next one asks again. A cancel ends the call, as everywhere."""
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
        found = _ask(ctx, client, request)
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


def _ask(ctx: JobContext, client: EngineClient, request: pb.LoudnessRequest) -> pb.LoudnessResponse:
    def tick() -> None:
        ctx.progress(1.0)  # nothing to tell: the analysis is as good as done

    give_up = time.monotonic() + BUSY_FOR_S
    while True:
        try:
            return client.loudness(request, on_tick=tick, timeout_s=DEADLINE_S + ANSWER_S)
        except EngineBusy as exc:
            again = time.monotonic() + max(1.0, exc.retry_after_s)
            if again > give_up:
                raise
        while (left := again - time.monotonic()) > 0:
            tick()
            time.sleep(min(TICK_S, left))
