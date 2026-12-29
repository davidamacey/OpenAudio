"""Fingerprints (understanding plan 3.4, A8): index every original with Olaf and record the audio it
shares with the library; find a short clip anywhere in it.

Writes to the index take a Postgres advisory lock (one writer); queries need none. Deleted
recordings stay in the index until `app/cli/fingerprints.py rebuild` and are dropped at query time.
Derived recordings (cleaned, stems, excerpts) are not indexed: they would match their parent.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.analysis import matches
from app.analysis.ask_context import clock
from app.db.enums import ModelTask, OutputKind
from app.db.session import get_direct_engine
from app.ml import catalog
from app.repositories import matches as matches_repo
from app.repositories import speakers as speakers_repo
from app.schemas.understanding import MAX_CLIP_S, FindClipParams
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.sound.olaf import Olaf, OlafError
from app.workers.context import JobContext, JobFailed
from app.workers.handlers.analysis import finish_run, model_run


def run_fingerprint(ctx: JobContext) -> None:
    rec = ctx.require_recording()
    if rec.parent_id is not None:
        ctx.summary = "Derived recordings are not fingerprinted; their original is."
        ctx.result = {"indexed": False}
        return
    path = ctx.canonical_path()
    me = str(rec.public_id)
    olaf = Olaf.for_library(ctx.scratch / "olaf-home")
    with model_run(ctx, ModelTask.fingerprint, catalog.OLAF_KEY, {}) as (_runner, run_id):
        try:
            ctx.settings.fingerprint_dir.mkdir(parents=True, exist_ok=True)
            with matches_repo.lock_index(get_direct_engine()):
                olaf.store(path, me)
            ctx.progress(0.5, force=True)
            results = olaf.query(path)
        except OlafError as exc:
            raise JobFailed(str(exc)) from exc
        with ctx.session() as db:
            known = matches_repo.indexed_originals(
                db, [str(m["path"]) for r in results for m in r.get("matches", [])]
            )
        known.pop(me, None)
        found = matches.recording_matches(
            results, me, rec.duration_s or 0.0, {p: d for p, (_i, d) in known.items()}
        )
        rows: dict[tuple[int, int, float], dict[str, Any]] = {}
        for m in found:
            other_id = known[m.other][0]
            for a, b, match in ((rec.id, other_id, m), (other_id, rec.id, matches.reverse(m, me))):
                rows.setdefault(
                    (a, b, match.start_s),
                    {
                        "recording_id": a,
                        "other_recording_id": b,
                        "kind": match.kind,
                        "start_s": match.start_s,
                        "end_s": match.end_s,
                        "other_start_s": match.other_start_s,
                        "other_end_s": match.other_end_s,
                        "score": match.score,
                    },
                )
        finish_run(
            ctx,
            run_id,
            lambda db: matches_repo.replace_for(db, rec.id, run_id, list(rows.values())),
        )
    dupes = sum(1 for m in found if m.kind == "duplicate")
    ctx.summary = (
        f"Fingerprinted; shares audio with {len({m.other for m in found})} other recordings"
        + (f" ({dupes} duplicates)." if dupes else ".")
        if found
        else "Fingerprinted; no other recording shares its audio."
    )
    ctx.result = {"matches": len(found), "duplicates": dupes}


def uploaded_clip(ctx: JobContext, key: str) -> tuple[Path, float]:
    """The uploaded clip decoded to FLAC in scratch, and its length. Olaf gets this copy: its own
    decoder has no length cap, and a header can understate what a file holds."""
    too_long = f"a clip is at most {MAX_CLIP_S:.0f} s"
    source = ctx.store.local_path(key)
    flac = ctx.scratch / "clip.flac"
    try:
        stated = ffmpeg.probe(source).duration_s
        if stated is not None and stated > MAX_CLIP_S + 0.5:
            raise JobFailed(too_long)
        ffmpeg.to_flac(source, flac, limit_s=MAX_CLIP_S)
    except ffmpeg.MediaError as exc:
        raise JobFailed(str(exc)) from exc
    sr, _channels, frames = media_audio.info(flac)
    if frames == 0:
        raise JobFailed(ffmpeg.EMPTY)
    if frames / sr > MAX_CLIP_S + 0.5:
        raise JobFailed(too_long)
    return flac, frames / sr


def run_find_clip(ctx: JobContext) -> None:
    params = FindClipParams.model_validate(ctx.params)
    exclude: set[str] = set()
    try:
        if params.upload_key is not None:
            clip, duration = uploaded_clip(ctx, params.upload_key)
            source = "the uploaded clip"
        else:
            rec = ctx.require_recording()
            start = params.start_s or 0.0
            end = params.end_s if params.end_s is not None else (rec.duration_s or 0.0)
            if end - start > MAX_CLIP_S + 0.05:
                raise JobFailed(
                    f"a clip is at most {MAX_CLIP_S:.0f} s; give start_s and end_s for a shorter range"
                )
            frames, sr = media_audio.read_frames(ctx.canonical_path(), start, end)
            clip = ctx.scratch / "clip.flac"
            media_audio.write_flac(clip, frames, sr)
            duration = frames.shape[0] / sr
            exclude.add(str(rec.public_id))
            source = f"{clock(start)}-{clock(end)} of {rec.name!r}"
        try:
            results = Olaf.for_library(ctx.scratch / "olaf-home").query(clip)
        except OlafError as exc:
            raise JobFailed(str(exc)) from exc
    finally:
        if params.upload_key is not None:
            ctx.store.delete_prefix(params.upload_key)
    with ctx.session() as db:
        known = matches_repo.indexed_originals(
            db, [str(m["path"]) for r in results for m in r.get("matches", [])]
        )
        refs = speakers_repo.recording_refs(db, [i for i, _d in known.values()])
    names = {i: name for i, (_pub, name) in refs.items()}
    hits = matches.clip_hits(results, duration, set(known) - exclude)
    found: list[dict[str, Any]] = [
        {
            "recording_id": h.other,
            "name": names.get(known[h.other][0], ""),
            "start_s": h.start_s,
            "end_s": min(h.end_s, known[h.other][1]),
            "score": h.score,
            "matched_fingerprints": h.count,
        }
        for h in hits
    ]
    report = ctx.scratch / "matches.json"
    report.write_text(json.dumps({"clip": source, "clip_s": duration, "matches": found}, indent=2))
    ctx.add_output(
        report,
        name="clip-matches.json",
        kind=OutputKind.report,
        fmt="json",
        media_type="application/json",
    )
    if found:
        where = "; ".join(f"{f['name']!r} at {clock(float(f['start_s']))}" for f in found[:5])
        ctx.summary = f"Found {source} in {len(found)} places: {where}" + (
            " and more." if len(found) > 5 else "."
        )
    else:
        ctx.summary = f"Did not find {source} anywhere else in the library."
    ctx.result = {"clip_s": round(duration, 2), "matches": found}
