"""Audio that becomes new recordings: clean (DPDFNet + loudness), separate (SAM Audio), trim,
split into clips, redact. Every result is a child recording that can be analysed (BE H1)."""

from __future__ import annotations

from uuid import UUID

import numpy as np
from sqlalchemy.orm import Session

from app.analysis.editing import split_plan, trim_plan
from app.db.enums import Derivation, Layer, ModelTask, RequestedVia
from app.ml import catalog
from app.ml.runtime import Enhancer, Separator, VoiceActivity
from app.repositories import analysis as analysis_repo
from app.repositories import labels as labels_repo
from app.repositories import quality as quality_repo
from app.repositories import recordings as rec_repo
from app.schemas.recordings import (
    CleanRequest,
    RedactRequest,
    SeparateRequest,
    SplitRequest,
    TrimRequest,
)
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.storage.base import remove_files
from app.workers.context import JobContext, JobFailed, RecordingRef
from app.workers.handlers.analysis import model_run

TRUE_PEAK_CEILING_DBTP = -1.0


def _collections(ctx: JobContext, rec: RecordingRef) -> list[int]:
    with ctx.session() as db:
        return rec_repo.collection_ids_of(db, rec.id)


def loudness_gain(integrated: float | None, true_peak: float | None, target: float) -> float:
    """Gain in dB to reach `target` LUFS without the true peak passing -1 dBTP."""
    if integrated is None:
        return 0.0
    gain = target - integrated
    if true_peak is not None:
        gain = min(gain, TRUE_PEAK_CEILING_DBTP - true_peak)
    return gain


def _queue_quality(db: Session, child_id: int, parent_id: int) -> None:
    """Score the cleaned audio, and the original when it has no score yet, so the two compare."""
    from app.services.work import queue_steps

    queue_steps(db, child_id, ["quality"], via=RequestedVia.ui)
    if quality_repo.of(db, parent_id) is None:
        queue_steps(db, parent_id, ["quality"], via=RequestedVia.ui)


def run_clean(ctx: JobContext) -> None:
    params = CleanRequest.model_validate(ctx.params)
    rec = ctx.require_recording()
    src = ctx.canonical_path()
    key = "Ceva-IP/DPDFNet:dpdfnet2_48khz_hr"
    with model_run(ctx, ModelTask.enhance, key, params.model_dump(mode="json")) as (runner, run_id):
        assert isinstance(runner, Enhancer)
        cleaned = ctx.scratch / "cleaned.flac"
        runner.enhance_file(
            src, cleaned, strength=params.strength, progress=lambda f: ctx.progress(0.85 * f)
        )
        note = ""
        if params.normalize_lufs is not None:
            loud = ffmpeg.loudness(cleaned)
            gain = loudness_gain(loud.integrated_lufs, loud.true_peak_dbtp, params.normalize_lufs)
            normalised = ctx.scratch / "normalised.flac"
            media_audio.apply_gain(cleaned, normalised, gain)
            cleaned = normalised
            note = f", loudness moved {gain:+.1f} dB toward {params.normalize_lufs:.0f} LUFS"
        child = ctx.add_child_recording(
            cleaned,
            name=f"{rec.name} (cleaned)",
            derivation=Derivation.cleaned,
            derived_by_run_id=run_id,
            collection_ids=_collections(ctx, rec),
        )
        with ctx.session() as db:
            retired = analysis_repo.make_current(db, run_id)
            if params.score_quality:
                _queue_quality(db, child.id, rec.id)
        remove_files(ctx.store, retired)
    ctx.summary = f"Cleaned {rec.name!r} with DPDFNet at strength {params.strength:.2f}{note}."
    ctx.result = {"recording_id": str(child.public_id)}


def run_separate(ctx: JobContext) -> None:
    params = SeparateRequest.model_validate(ctx.params)
    rec = ctx.require_recording()
    path = ctx.canonical_path()
    start = params.start_s or 0.0
    end = params.end_s if params.end_s is not None else (rec.duration_s or 0.0)
    key = f"facebook/sam-audio-{params.size}"
    with model_run(ctx, ModelTask.separation, key, params.model_dump(mode="json")) as (
        runner,
        run_id,
    ):
        assert isinstance(runner, Separator)
        targets, residuals = [], []
        cursor = start
        while cursor < end - 1e-3:
            stop = min(end, cursor + runner.chunk_s)
            chunk = media_audio.read_mono(path, runner.sample_rate, cursor, stop)
            out = runner.separate(chunk, params.prompt)
            n = chunk.size
            targets.append(np.pad(out.target, (0, max(0, n - out.target.size)))[:n])
            residuals.append(np.pad(out.residual, (0, max(0, n - out.residual.size)))[:n])
            cursor = stop
            ctx.progress((cursor - start) / max(1e-6, end - start))
        if not targets:
            raise JobFailed("the chosen range is empty")
        sr = runner.sample_rate
        stem_path = ctx.scratch / "stem.flac"
        media_audio.write_flac(stem_path, np.concatenate(targets)[:, None], sr)
        collections = _collections(ctx, rec)
        span = (
            "" if params.start_s is None and params.end_s is None else f" {start:.1f}-{end:.1f} s"
        )
        stem = ctx.add_child_recording(
            stem_path,
            name=f"{rec.name}: {params.prompt}{span}",
            derivation=Derivation.stem,
            derived_by_run_id=run_id,
            collection_ids=collections,
        )
        result = {"stem_id": str(stem.public_id)}
        if params.keep_residual:
            res_path = ctx.scratch / "residual.flac"
            media_audio.write_flac(res_path, np.concatenate(residuals)[:, None], sr)
            residual = ctx.add_child_recording(
                res_path,
                name=f"{rec.name}: without {params.prompt}{span}",
                derivation=Derivation.residual,
                derived_by_run_id=run_id,
                collection_ids=collections,
            )
            result["residual_id"] = str(residual.public_id)
        with ctx.session() as db:
            retired = analysis_repo.make_current(db, run_id)
        remove_files(ctx.store, retired)
    ctx.summary = f"Separated {params.prompt!r} from {rec.name!r} with SAM Audio {params.size}."
    ctx.result = result


def speech_regions(ctx: JobContext) -> list[tuple[float, float]]:
    """Speech regions of the recording: the current VAD layer, else Silero VAD run now."""
    rec = ctx.require_recording()
    with ctx.session() as db:
        stored = analysis_repo.turns_of_current(db, rec.id, Layer.speech)
    if stored:
        return [(a, b) for a, b, _ in stored]
    with catalog.registry().use("silero-vad-6") as runner:
        assert isinstance(runner, VoiceActivity)
        audio = media_audio.read_mono(ctx.canonical_path(), runner.sample_rate)
        return [(r.start_s, r.end_s) for r in runner.speech(audio, 0.5)]


def run_trim(ctx: JobContext) -> None:
    params = TrimRequest.model_validate(ctx.params)
    rec = ctx.require_recording()
    duration = rec.duration_s or 0.0
    keep = trim_plan(
        speech_regions(ctx),
        duration,
        edges=params.edges,
        max_pause_s=params.max_pause_s,
        pad_s=params.pad_s,
    )
    if not keep:
        raise JobFailed("no speech was found, so there is nothing to keep")
    out = ctx.scratch / "trimmed.flac"
    new_duration = media_audio.concat_regions(ctx.canonical_path(), out, keep)
    child = ctx.add_child_recording(
        out,
        name=f"{rec.name} (trimmed)",
        derivation=Derivation.trimmed,
        collection_ids=_collections(ctx, rec),
    )
    ctx.summary = f"Trimmed {rec.name!r} from {duration:.1f} s to {new_duration:.1f} s."
    ctx.result = {"recording_id": str(child.public_id), "duration_s": new_duration}


def run_split(ctx: JobContext) -> None:
    params = SplitRequest.model_validate(ctx.params)
    rec = ctx.require_recording()
    clips = split_plan(
        speech_regions(ctx),
        rec.duration_s or 0.0,
        min_pause_s=params.min_pause_s,
        min_clip_s=params.min_clip_s,
        max_clip_s=params.max_clip_s,
        pad_s=params.pad_s,
    )
    if not clips:
        raise JobFailed("no clip long enough was found")
    collections = _collections(ctx, rec)
    ids = []
    for i, (start, end) in enumerate(clips, start=1):
        out = ctx.scratch / f"clip-{i:04d}.flac"
        media_audio.concat_regions(ctx.canonical_path(), out, [(start, end)])
        child = ctx.add_child_recording(
            out,
            name=f"{rec.name} clip {i:03d} ({start:.1f}-{end:.1f} s)",
            derivation=Derivation.excerpt,
            collection_ids=collections,
        )
        ids.append(str(child.public_id))
        ctx.progress(i / len(clips))
    ctx.summary = f"Split {rec.name!r} into {len(clips)} clips at pauses."
    ctx.result = {"recording_ids": ids}


def run_redact(ctx: JobContext) -> None:
    params = RedactRequest.model_validate(ctx.params)
    rec = ctx.require_recording()
    ranges = [(r.start_s, r.end_s) for r in params.ranges]
    if params.annotation_ids:
        with ctx.session() as db:
            spans = labels_repo.spans_for_public(
                db, rec.id, [UUID(str(a)) for a in params.annotation_ids]
            )
        if len(spans) != len(set(params.annotation_ids)):
            raise JobFailed("some annotations are not on this recording")
        ranges.extend(spans)
    out = ctx.scratch / "redacted.flac"
    count = media_audio.blank_ranges(ctx.canonical_path(), out, ranges, params.mode)
    child = ctx.add_child_recording(
        out,
        name=f"{rec.name} (redacted)",
        derivation=Derivation.redacted,
        collection_ids=_collections(ctx, rec),
    )
    total = sum(b - a for a, b in ranges)
    verb = "Bleeped" if params.mode == "bleep" else "Muted"
    ctx.summary = f"{verb} {count} passages ({total:.1f} s) in a redacted copy of {rec.name!r}."
    ctx.result = {"recording_id": str(child.public_id), "ranges": count}
