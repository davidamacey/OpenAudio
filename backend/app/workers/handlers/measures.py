"""The quality step (understanding plan 3.4), per 10 s window: Distill-MOS on speech, Audiobox Aesthetics on
everything."""

from __future__ import annotations

from contextlib import nullcontext
from typing import Any

import numpy as np

from app.analysis import logic, scoring
from app.analysis.scoring import QualityWindow, speech_in, speech_parts
from app.db.enums import Layer, ModelTask
from app.ml import catalog
from app.ml.runtime import QualityScorer
from app.repositories import analysis as repo
from app.repositories import quality as quality_repo
from app.sound import audio as media_audio
from app.workers.context import JobContext, JobFailed
from app.workers.handlers.analysis import finish_run, model_run

QUALITY_WINDOW_S = 10.0
MIN_MOS_SPEECH_S = 1.0


def speech_turns(ctx: JobContext) -> tuple[list[tuple[float, float, int | None]], bool]:
    """Speaker turns, else speech regions; and whether either step has run at all."""
    rec = ctx.require_recording()
    with ctx.session() as db:
        turns = repo.turns_of_current(db, rec.id, Layer.speaker) or repo.turns_of_current(
            db, rec.id, Layer.speech
        )
        looked = any(
            repo.current_run(db, rec.id, kind) for kind in (ModelTask.vad, ModelTask.diarization)
        )
    return turns, looked


def run_voice(ctx: JobContext) -> None:
    """A job of before the audio engine measured voices: queued then, or retried on an install without one."""
    raise JobFailed(
        "the audio engine measures voices now: start the voice measurements again, on an install that has it"
    )


def run_quality(ctx: JobContext) -> None:
    rec = ctx.require_recording()
    turns, looked = speech_turns(ctx)
    if not looked:
        raise JobFailed("quality needs speech regions: run VAD or diarization first")
    speech = logic.merged_spans(turns)
    path = ctx.canonical_path()
    spans = logic.windows(rec.duration_s or 0.0, QUALITY_WINDOW_S, QUALITY_WINDOW_S)
    reg = catalog.registry()
    aesthetics_present = catalog.BY_KEY[catalog.AESTHETICS_KEY].present(ctx.settings)
    scorer = catalog.MOS_KEY + (f"+{catalog.AESTHETICS_KEY}" if aesthetics_present else "")
    with model_run(ctx, ModelTask.quality, catalog.MOS_KEY, {"scorer": scorer}) as (mos, run_id):
        assert isinstance(mos, QualityScorer)
        windows: list[QualityWindow] = []
        aes: QualityScorer | None = None
        with reg.use(catalog.AESTHETICS_KEY) if aesthetics_present else nullcontext() as runner:
            if runner is not None:
                assert isinstance(runner, QualityScorer)
                aes = runner
            for i, span in enumerate(spans):
                chunk = media_audio.read_mono(path, mos.sample_rate, span.start_s, span.end_s)
                spoken = speech_in(span.start_s, span.end_s, speech)
                mos_value = None
                if spoken >= MIN_MOS_SPEECH_S:
                    parts = [
                        chunk[
                            int((a - span.start_s) * mos.sample_rate) : int(
                                (b - span.start_s) * mos.sample_rate
                            )
                        ]
                        for a, b in speech_parts(span.start_s, span.end_s, speech)
                    ]
                    mos_value = mos.score(np.concatenate(parts), speech=True).speech_mos
                axes: dict[str, float] = {}
                if aes is not None and scoring.rms_dbfs(chunk) > scoring.SILENT_DBFS:
                    got = aes.score(chunk, speech=spoken > 0)
                    axes = {
                        k: v
                        for k, v in (("pq", got.pq), ("pc", got.pc), ("ce", got.ce), ("cu", got.cu))
                        if v is not None
                    }
                windows.append(QualityWindow(span.start_s, span.end_s, spoken, mos_value, axes))
                ctx.progress(i / max(1, len(spans)))
        total = scoring.total_quality(windows)
        values: dict[str, Any] = {
            "speech_mos": total.speech_mos,
            "aes_pq": total.axes["pq"],
            "aes_pc": total.axes["pc"],
            "aes_ce": total.axes["ce"],
            "aes_cu": total.axes["cu"],
            "speech_s": total.speech_s,
            "scorer": scorer,
            "windows": scoring.bounded(windows),
        }
        finish_run(ctx, run_id, lambda db: quality_repo.upsert(db, rec.id, run_id, values))
    mos_text = (
        f"speech MOS {total.speech_mos:.2f} of 5" if total.speech_mos else "no speech to rate"
    )
    pq = total.axes["pq"]
    ctx.summary = f"Quality: {mos_text}" + (
        f", production quality {pq:.1f} of 10." if pq is not None else "."
    )
    ctx.result = {"speech_mos": total.speech_mos, "aesthetics": total.axes, "scorer": scorer}
