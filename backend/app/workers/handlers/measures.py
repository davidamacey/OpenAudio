"""The quality step (understanding plan 3.4): Distill-MOS on the speech of each 10 s window."""

from __future__ import annotations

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
    scorer = catalog.MOS_KEY
    with model_run(ctx, ModelTask.quality, scorer, {"scorer": scorer}) as (mos, run_id):
        assert isinstance(mos, QualityScorer)
        windows: list[QualityWindow] = []
        for i, span in enumerate(spans):
            spoken = speech_in(span.start_s, span.end_s, speech)
            mos_value = None
            if spoken >= MIN_MOS_SPEECH_S:
                chunk = media_audio.read_mono(path, mos.sample_rate, span.start_s, span.end_s)
                parts = [
                    chunk[
                        int((a - span.start_s) * mos.sample_rate) : int(
                            (b - span.start_s) * mos.sample_rate
                        )
                    ]
                    for a, b in speech_parts(span.start_s, span.end_s, speech)
                ]
                mos_value = mos.score(np.concatenate(parts), speech=True).speech_mos
            windows.append(QualityWindow(span.start_s, span.end_s, spoken, mos_value))
            ctx.progress(i / max(1, len(spans)))
        total = scoring.total_quality(windows)
        values: dict[str, Any] = {
            "speech_mos": total.speech_mos,
            "speech_s": total.speech_s,
            "scorer": scorer,
            "windows": scoring.bounded(windows),
        }
        finish_run(ctx, run_id, lambda db: quality_repo.upsert(db, rec.id, run_id, values))
    mos_text = (
        f"speech MOS {total.speech_mos:.2f} of 5" if total.speech_mos else "no speech to rate"
    )
    ctx.summary = f"Quality: {mos_text}."
    ctx.result = {"speech_mos": total.speech_mos, "scorer": scorer}
