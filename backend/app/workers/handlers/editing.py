"""Audio that becomes new recordings by cutting: trim, split into clips, redact. Every result is a child
recording that can be analysed (BE H1)."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from app.analysis.editing import split_plan, trim_plan
from app.db.enums import Derivation, Layer
from app.ml import catalog
from app.ml.runtime import VoiceActivity
from app.repositories import analysis as analysis_repo
from app.repositories import labels as labels_repo
from app.schemas.recordings import (
    RedactRequest,
    SplitRequest,
    TrimRequest,
)
from app.sound import audio as media_audio
from app.workers.context import JobContext, JobFailed
from app.workers.storing import Files, files_with_rows, store_child


def _add_version(ctx: JobContext, flac: Path, *, name: str, derivation: Derivation) -> UUID:
    """Store a file as a child recording; answers its public id."""
    child = ctx.new_child(flac, name=name, derivation=derivation)
    files = Files()
    with files_with_rows(ctx, files) as transaction:
        store_child(ctx, child, files)
        with transaction() as db:
            ctx.lock_running(db)
            ctx.add_child_recording(db, child)
    return child.public_id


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
    child = _add_version(
        ctx,
        out,
        name=f"{rec.name} (trimmed)",
        derivation=Derivation.trimmed,
    )
    ctx.summary = f"Trimmed {rec.name!r} from {duration:.1f} s to {new_duration:.1f} s."
    ctx.result = {"recording_id": str(child), "duration_s": new_duration}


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
    ids = []
    for i, (start, end) in enumerate(clips, start=1):
        out = ctx.scratch / f"clip-{i:04d}.flac"
        media_audio.concat_regions(ctx.canonical_path(), out, [(start, end)])
        child = _add_version(
            ctx,
            out,
            name=f"{rec.name} clip {i:03d} ({start:.1f}-{end:.1f} s)",
            derivation=Derivation.excerpt,
        )
        ids.append(str(child))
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
    child = _add_version(
        ctx,
        out,
        name=f"{rec.name} (redacted)",
        derivation=Derivation.redacted,
    )
    total = sum(b - a for a, b in ranges)
    verb = "Bleeped" if params.mode == "bleep" else "Muted"
    ctx.summary = f"{verb} {count} passages ({total:.1f} s) in a redacted copy of {rec.name!r}."
    ctx.result = {"recording_id": str(child), "ranges": count}
