"""The embed step (10 s windows every 5 s, silent ones skipped) and the text embedding the query
worker returns for a search (understanding plan 3.4, A6)."""

from __future__ import annotations

import numpy as np

from app.analysis import logic, scoring
from app.db.enums import ModelTask
from app.ml import catalog
from app.ml.runtime import AudioEmbedder
from app.repositories import search as search_repo
from app.sound import audio as media_audio
from app.workers.context import JobContext
from app.workers.handlers.analysis import finish_run, model_run

WINDOW_S = 10.0
HOP_S = 5.0
BATCH = 16


def run_embed(ctx: JobContext) -> None:
    rec = ctx.require_recording()
    path = ctx.canonical_path()
    spans = logic.windows(rec.duration_s or 0.0, WINDOW_S, HOP_S)
    params = {"window_s": WINDOW_S, "hop_s": HOP_S, "silent_dbfs": scoring.SILENT_DBFS}
    with model_run(ctx, ModelTask.audio_embedding, catalog.CLAP_KEY, params) as (runner, run_id):
        assert isinstance(runner, AudioEmbedder)
        rows: list[tuple[float, float, list[float]]] = []
        pending: list[tuple[float, float]] = []
        audio_batch: list[np.ndarray] = []
        skipped = 0

        def flush() -> None:
            if not pending:
                return
            vectors = runner.embed_audio(audio_batch)
            rows.extend((a, b, vec.tolist()) for (a, b), vec in zip(pending, vectors, strict=True))
            pending.clear()
            audio_batch.clear()

        for i, span in enumerate(spans):
            chunk = media_audio.read_mono(path, runner.sample_rate, span.start_s, span.end_s)
            if (
                chunk.size < runner.sample_rate // 2
                or scoring.rms_dbfs(chunk) < scoring.SILENT_DBFS
            ):
                skipped += 1
                continue
            pending.append((span.start_s, span.end_s))
            audio_batch.append(chunk)
            if len(pending) >= BATCH:
                flush()
            ctx.progress(i / max(1, len(spans)))
        flush()
        finish_run(ctx, run_id, lambda db: search_repo.add_windows(db, rec.id, run_id, rows))
    ctx.summary = f"Indexed {len(rows)} windows for search" + (
        f" ({skipped} silent ones skipped)." if skipped else "."
    )
    ctx.result = {"windows": len(rows), "skipped": skipped}


def embed_text(text: str) -> list[float]:
    """The query worker's answer to one search: the text's unit vector."""
    with catalog.registry().use(catalog.CLAP_KEY) as runner:
        assert isinstance(runner, AudioEmbedder)
        return [float(x) for x in runner.embed_text([text])[0]]
