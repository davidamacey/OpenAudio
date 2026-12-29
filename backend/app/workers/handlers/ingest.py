"""Ingest: probe the untouched original, transcode to canonical FLAC, store peaks (BE C6, H10).

URL import downloads first (SSRF checks on every hop) and then ingests the same way.
"""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from app.core.errors import Conflict
from app.db.enums import JobKind, RecordingStatus, RequestedVia
from app.db.models import Recording
from app.jobs import flow
from app.jobs.params import IngestParams, StepParams, UrlImportParams, engine_only
from app.ml import catalog
from app.repositories import collections as coll_repo
from app.services import analysis_defaults
from app.services import ingest as ingest_service
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.sound.fetch import FetchError, download
from app.sound.peaks import write_peaks
from app.storage import base as keys
from app.workers.context import JobContext, JobFailed


def ingest_file(ctx: JobContext, recording_id: int, original: Path) -> float:
    """Probe, enforce MAX_AUDIO_SECONDS, transcode, store canonical and peaks. Returns duration."""
    try:
        meta = ffmpeg.probe(original)
        if meta.duration_s is not None and meta.duration_s > ctx.settings.max_audio_seconds:
            raise JobFailed(
                f"the audio is {meta.duration_s / 60:.0f} min long; the limit is "
                f"{ctx.settings.max_audio_seconds / 60:.0f} min (MAX_AUDIO_SECONDS)"
            )
        ctx.progress(0.1, force=True)
        flac = ctx.scratch / "canonical.flac"
        ffmpeg.to_flac(original, flac, limit_s=ctx.settings.max_audio_seconds)
    except ffmpeg.MediaError as exc:
        raise JobFailed(str(exc)) from exc
    sr, channels, frames = media_audio.info(flac)
    if frames == 0:
        raise JobFailed(ffmpeg.EMPTY)
    duration = frames / sr
    if duration > ctx.settings.max_audio_seconds:
        # The decode stopped just past the limit, so `duration` is not the file's length.
        raise JobFailed(
            f"the audio is longer than MAX_AUDIO_SECONDS ({ctx.settings.max_audio_seconds} s)"
        )
    ctx.progress(0.8, force=True)
    peaks = ctx.scratch / "peaks.json"
    write_peaks(flac, peaks)
    with ctx.session() as db:
        rec = db.get(Recording, recording_id)
        if rec is None:
            raise JobFailed("the recording was deleted during ingest")
        rec.canonical_key = keys.canonical_key(rec.public_id)
        rec.peaks_key = keys.peaks_key(rec.public_id)
        ctx.store.put(rec.canonical_key, flac)
        ctx.store.put(rec.peaks_key, peaks)
        rec.container = meta.container
        rec.codec = meta.codec
        rec.duration_s = duration
        rec.sample_rate = sr
        rec.channels = channels
        rec.status = RecordingStatus.ready
        rec.error = None
    return duration


def _queue_fingerprint(ctx: JobContext, recording_id: int) -> None:
    """Every ingested original is fingerprinted (duplicates and clip finding), whatever the analysis
    settings say, when Olaf is in the image."""
    if not catalog.BY_KEY[catalog.OLAF_KEY].present(ctx.settings):
        return
    with ctx.session() as db:
        job = flow.create(
            db,
            JobKind.fingerprint,
            StepParams(),
            via=RequestedVia.upload,
            recording_id=recording_id,
        )
        flow.enqueue(db, job)


def _queue_analysis(ctx: JobContext, recording_id: int) -> None:
    """Upload auto-analysis: the same chain `/analyze` builds, from the saved settings (BE M3, L5)."""
    from app.services import engine_steps
    from app.services.ask import listen_off_reason
    from app.services.work import build_analyze_chain

    with ctx.session() as db:
        defaults = analysis_defaults.load(db)
        off = analysis_defaults.switched_off(db)
        there = bool(engine_steps.on_engine())
        # Asked for by nobody just now, so what is switched off is left out, and with no engine set up
        # what only an engine does, and captions while nothing hears audio.
        steps = [s for s in defaults.steps if s not in off and (there or not engine_only(s))]
        if "caption" in steps and listen_off_reason(ctx.settings):
            steps.remove("caption")
        if not defaults.auto_analyze or not steps:
            return
        parent = build_analyze_chain(
            db,
            recording_id,
            steps,
            defaults.options,
            via=RequestedVia.upload,
        )
        flow.start_children(db, parent)


def run_ingest(ctx: JobContext) -> None:
    rec = ctx.require_recording()
    params = IngestParams.model_validate(ctx.params)
    if rec.original_key is None:
        raise JobFailed("the recording has no original file")
    # Any error ends the job failed, and `flow.finish` then fails the recording with its message.
    duration = ingest_file(ctx, rec.id, ctx.store.local_path(rec.original_key))
    ctx.summary = f"Ingested {rec.name!r}: {duration:.1f} s of audio."
    ctx.result = {"duration_s": duration}
    _queue_fingerprint(ctx, rec.id)
    if params.analyze:
        _queue_analysis(ctx, rec.id)


def run_url_import(ctx: JobContext) -> None:
    params = UrlImportParams.model_validate(ctx.params)
    target = ctx.scratch / "download"
    limit = ctx.settings.max_upload_bytes
    try:
        final_url, sha, size = download(
            params.url, target, limit, on_progress=lambda n: ctx.progress(0.5 * n / limit)
        )
    except FetchError as exc:
        raise JobFailed(str(exc)) from exc
    name = Path(final_url.split("?", 1)[0].rstrip("/")).name or "download"
    refused: str | None = None
    with ctx.session() as db:
        # Jobs before recordings, parents first: the lock order every path keeps.
        job = flow.lock_lineage(db, ctx.job_id)
        collection = (
            coll_repo.by_public_id(db, UUID(str(params.collection_id)))
            if params.collection_id
            else None
        )
        try:
            rec, new = ingest_service.admit_download(
                db,
                ctx.store,
                target,
                sha,
                size,
                name,
                collection=collection,
                job_id=ctx.job_id,
            )
        except Conflict as exc:
            refused = exc.detail
            # A recording an earlier delivery found is another job's to ingest now: this import's
            # failure must not fail it, so the job lets go of it (committed below).
            if job is not None:
                job.recording_id = None
        else:
            if job is not None:
                job.recording_id = rec.id
            if not new:
                ctx.summary = f"Already in the library as {rec.name!r}."
                ctx.result = {"recording_id": str(rec.public_id), "duplicate": True}
                return
            rec_id, rec_public, original = rec.id, rec.public_id, rec.original_key
    if refused is not None:
        raise JobFailed(refused)
    assert original is not None
    # As for an upload, any error from here fails the job and with it the recording.
    duration = ingest_file(ctx, rec_id, ctx.store.local_path(original))
    ctx.summary = f"Imported {name!r}: {duration:.1f} s of audio."
    ctx.result = {"recording_id": str(rec_public), "duration_s": duration}
    _queue_fingerprint(ctx, rec_id)
    if params.analyze:
        _queue_analysis(ctx, rec_id)
