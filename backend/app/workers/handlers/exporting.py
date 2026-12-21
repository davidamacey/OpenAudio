"""Export jobs (A10): labels in seven formats, audio regions, stems, per-speaker clips, collection
archives and LJSpeech-style voice datasets. Zip entries are named by public id only, never by a
user's file name (BE H6); regions are cut before any resampling, with soxr (BE "Export")."""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path
from uuid import UUID

import numpy as np
import soundfile as sf

from app.analysis.logic import words_in
from app.db.enums import Derivation, Layer, OutputKind
from app.db.models import Annotation, Speaker
from app.labels.formats import FORMAT_EXTENSIONS, LabelItem, render
from app.ml.runtime import Word
from app.repositories import labels as labels_repo
from app.repositories import recordings as rec_repo
from app.repositories import speakers as speakers_repo
from app.schemas.exports import ExportRequest
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.workers.context import JobContext, JobFailed, RecordingRef

AUDIO_TYPES = {"wav": "audio/wav", "flac": "audio/flac", "mp3": "audio/mpeg"}
VOICE_DATASET_SR = 22050


def _safe_name(name: str) -> str:
    """A download name for Content-Disposition (never used as a storage path)."""
    return re.sub(r"[^\w .()-]+", "_", name).strip() or "export"


def _recordings(ctx: JobContext, body: ExportRequest) -> list[RecordingRef]:
    with ctx.session() as db:
        if body.kind == "collection":
            assert ctx.collection_id is not None
            rows = rec_repo.in_collection(db, ctx.collection_id)
        elif body.recording_ids:
            ids = rec_repo.ids_for_public(db, body.recording_ids)
            rows = rec_repo.by_ids(db, list(ids.values()))
        else:
            # A tool pipeline exports the recording it has just ingested.
            return [ctx.recording] if ctx.recording is not None else []
        return [RecordingRef.of(r) for r in rows]


def label_items(db_rows: list[Annotation], speakers: dict[int, Speaker]) -> list[LabelItem]:
    items = []
    for a in db_rows:
        spk = speakers.get(a.speaker_id) if a.speaker_id else None
        items.append(
            LabelItem(
                start_s=a.start_s,
                end_s=a.end_s,
                label=a.label or "",
                layer=a.layer,
                confidence=a.confidence,
                speaker=(spk.display_name or spk.local_label) if spk else None,
                attrs=dict(a.attrs),
            )
        )
    return items


def _labels_text(ctx: JobContext, rec: RecordingRef, body: ExportRequest, fmt: str) -> str:
    layers = body.layers
    if layers is None and fmt == "rttm":
        layers = [Layer.speaker]
    if layers is None and fmt in ("srt", "vtt"):
        layers = [Layer.transcript]
    with ctx.session() as db:
        rows = labels_repo.all_for_export(db, rec.id, layers, body.start_s, body.end_s)
        speakers = speakers_repo.by_ids(db, [a.speaker_id for a in rows if a.speaker_id])
        items = label_items(rows, speakers)
    return render(fmt, items, name=rec.name, duration_s=rec.duration_s or 0.0)


def _write_audio_region(
    ctx: JobContext, rec: RecordingRef, body: ExportRequest, fmt: str, dest: Path
) -> None:
    start = body.start_s or 0.0
    end = body.end_s if body.end_s is not None else (rec.duration_s or 0.0)
    frames, sr = media_audio.read_frames(ctx.canonical_path(rec), start, end)
    if frames.shape[0] == 0:
        raise JobFailed("the chosen region is empty")
    if body.sample_rate and body.sample_rate != sr:
        frames, sr = media_audio.resample(frames, sr, body.sample_rate), body.sample_rate
    raw = ctx.scratch / f"region-{rec.public_id}.flac"
    media_audio.write_flac(raw, frames, sr)
    if fmt == "flac":
        raw.replace(dest)
    else:
        ffmpeg.encode(raw, dest, fmt)


def _zip_output(
    ctx: JobContext, files: list[tuple[str, Path]], extra: dict[str, str], name: str
) -> None:
    archive = ctx.scratch / "export.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, path in files:
            zf.write(path, arcname)
        for arcname, text in extra.items():
            zf.writestr(arcname, text)
    ctx.add_output(
        archive, name=name, kind=OutputKind.archive, fmt="zip", media_type="application/zip"
    )


def run_export(ctx: JobContext) -> None:
    body = ExportRequest.model_validate(ctx.params)
    recs = _recordings(ctx, body)
    if not recs:
        raise JobFailed("nothing to export")
    handler = {
        "labels": _export_labels,
        "audio": _export_audio,
        "stems": _export_stems,
        "speaker_clips": _export_speaker_clips,
        "collection": _export_collection,
        "voice_dataset": _export_voice_dataset,
    }[body.kind]
    handler(ctx, body, recs)


def _export_labels(ctx: JobContext, body: ExportRequest, recs: list[RecordingRef]) -> None:
    ext, media_type = FORMAT_EXTENSIONS[body.format]
    if len(recs) == 1:
        rec = recs[0]
        path = ctx.scratch / f"labels.{ext}"
        path.write_text(_labels_text(ctx, rec, body, body.format), encoding="utf-8")
        ctx.add_output(
            path,
            name=f"{_safe_name(rec.name)}.{ext}",
            kind=OutputKind.labels,
            fmt=ext,
            media_type=media_type,
        )
    else:
        texts = {f"{r.public_id}.{ext}": _labels_text(ctx, r, body, body.format) for r in recs}
        manifest = {"recordings": [{"id": str(r.public_id), "name": r.name} for r in recs]}
        texts["manifest.json"] = json.dumps(manifest, indent=2, ensure_ascii=False)
        _zip_output(ctx, [], texts, f"labels-{body.format}.zip")
    ctx.summary = f"Exported {body.format.upper()} labels for {len(recs)} recording(s)."


def _export_audio(ctx: JobContext, body: ExportRequest, recs: list[RecordingRef]) -> None:
    if len(recs) == 1:
        rec = recs[0]
        dest = ctx.scratch / f"audio.{body.format}"
        _write_audio_region(ctx, rec, body, body.format, dest)
        ctx.add_output(
            dest,
            name=f"{_safe_name(rec.name)}.{body.format}",
            kind=OutputKind.audio,
            fmt=body.format,
            media_type=AUDIO_TYPES[body.format],
        )
    else:
        files = []
        for rec in recs:
            dest = ctx.scratch / f"{rec.public_id}.{body.format}"
            _write_audio_region(ctx, rec, body, body.format, dest)
            files.append((dest.name, dest))
        _zip_output(ctx, files, {}, f"audio-{body.format}.zip")
    span = "" if body.start_s is None and body.end_s is None else " (region)"
    ctx.summary = f"Exported {body.format.upper()} audio{span} for {len(recs)} recording(s)."


def _export_stems(ctx: JobContext, body: ExportRequest, recs: list[RecordingRef]) -> None:
    files = []
    manifest = []
    with ctx.session() as db:
        for rec in recs:
            for child in rec_repo.tree(db, rec.id):
                if (
                    child.derivation in (Derivation.stem, Derivation.residual)
                    and child.canonical_key
                ):
                    arc = f"{rec.public_id}/{child.public_id}-{child.derivation.value}.flac"
                    files.append((arc, ctx.store.local_path(child.canonical_key)))
                    manifest.append(
                        {"file": arc, "name": child.name, "derivation": child.derivation.value}
                    )
    if not files:
        raise JobFailed("these recordings have no separated stems yet; run Separate first")
    _zip_output(
        ctx,
        files,
        {"manifest.json": json.dumps(manifest, indent=2, ensure_ascii=False)},
        "stems.zip",
    )
    ctx.summary = f"Exported {len(files)} stems."


def _speaker_turns(
    ctx: JobContext, rec: RecordingRef, speaker_id: UUID | None
) -> list[tuple[Speaker, list[Annotation]]]:
    with ctx.session() as db:
        speakers = speakers_repo.of_recording(db, rec.id)
        if speaker_id is not None:
            speakers = [s for s in speakers if s.public_id == speaker_id]
        rows = labels_repo.all_for_export(db, rec.id, [Layer.speaker], None, None)
        return [(s, [a for a in rows if a.speaker_id == s.id]) for s in speakers]


def _export_speaker_clips(ctx: JobContext, body: ExportRequest, recs: list[RecordingRef]) -> None:
    """One folder per speaker (named by speaker id) with every turn as a WAV, plus a CSV index."""
    files: list[tuple[str, Path]] = []
    index = io.StringIO()
    writer = csv.writer(index, lineterminator="\n")
    writer.writerow(["file", "recording_id", "speaker_id", "speaker", "start_s", "end_s"])
    for rec in recs:
        for spk, turns in _speaker_turns(ctx, rec, body.speaker_id):
            for n, turn in enumerate(turns, start=1):
                frames, sr = media_audio.read_frames(
                    ctx.canonical_path(rec), turn.start_s, turn.end_s
                )
                path = ctx.scratch / f"{spk.public_id}-{n:04d}.wav"
                sf.write(str(path), frames, sr, subtype="PCM_16")
                arc = f"{spk.public_id}/{n:04d}.wav"
                files.append((arc, path))
                writer.writerow(
                    [
                        arc,
                        rec.public_id,
                        spk.public_id,
                        spk.display_name or spk.local_label,
                        f"{turn.start_s:.3f}",
                        f"{turn.end_s:.3f}",
                    ]
                )
    if not files:
        raise JobFailed("no speaker turns to export; run diarization first")
    _zip_output(ctx, files, {"clips.csv": index.getvalue()}, "speaker-clips.zip")
    ctx.summary = f"Exported {len(files)} speaker clips."


def _export_collection(ctx: JobContext, body: ExportRequest, recs: list[RecordingRef]) -> None:
    """Every recording's canonical FLAC and all its labels as JSON, named by public id (BE H6)."""
    files = []
    texts: dict[str, str] = {}
    for rec in recs:
        if rec.canonical_key:
            files.append((f"{rec.public_id}.flac", ctx.store.local_path(rec.canonical_key)))
        texts[f"{rec.public_id}.json"] = _labels_text(
            ctx,
            rec,
            body.model_copy(update={"layers": None, "start_s": None, "end_s": None}),
            "json",
        )
    texts["collection.json"] = json.dumps(
        {
            "recordings": [
                {"id": str(r.public_id), "name": r.name, "duration_s": r.duration_s} for r in recs
            ]
        },
        indent=2,
        ensure_ascii=False,
    )
    _zip_output(ctx, files, texts, "collection.zip")
    ctx.summary = f"Exported a collection of {len(recs)} recordings with all their labels."


def _words(ctx: JobContext, rec: RecordingRef) -> list[Word]:
    with ctx.session() as db:
        segments = labels_repo.all_for_export(db, rec.id, [Layer.transcript], None, None)
        words = labels_repo.words_of(db, [s.id for s in segments])
    return [Word(w.start_s, w.end_s, w.word) for s in segments for w in words.get(s.id, [])]


def _export_voice_dataset(ctx: JobContext, body: ExportRequest, recs: list[RecordingRef]) -> None:
    """LJSpeech layout: wavs/<id>.wav (22.05 kHz mono 16-bit) and metadata.csv `id|text|text`.
    Turns with no transcribed words are left out (a TTS dataset needs text)."""
    files: list[tuple[str, Path]] = []
    lines: list[str] = []
    skipped = 0
    for rec in recs:
        words = _words(ctx, rec)
        for spk, turns in _speaker_turns(ctx, rec, body.speaker_id):
            for n, turn in enumerate(turns, start=1):
                text = " ".join(w.word for w in words_in(words, turn.start_s, turn.end_s)).strip()
                if not text:
                    skipped += 1
                    continue
                mono = media_audio.read_mono(
                    ctx.canonical_path(rec), VOICE_DATASET_SR, turn.start_s, turn.end_s
                )
                clip_id = f"{spk.public_id}-{n:04d}"
                path = ctx.scratch / f"{clip_id}.wav"
                sf.write(str(path), np.clip(mono, -1, 1), VOICE_DATASET_SR, subtype="PCM_16")
                files.append((f"wavs/{clip_id}.wav", path))
                clean = text.replace("|", " ")
                lines.append(f"{clip_id}|{clean}|{clean}")
    if not files:
        raise JobFailed(
            "no transcribed turns for this speaker; run diarization and transcription first"
        )
    _zip_output(ctx, files, {"metadata.csv": "\n".join(lines) + "\n"}, "voice-dataset.zip")
    ctx.summary = f"Built a voice dataset of {len(files)} clips" + (
        f"; {skipped} turns had no transcript and were left out." if skipped else "."
    )
    ctx.result = {"clips": len(files), "skipped": skipped}
