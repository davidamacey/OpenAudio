"""Analysis steps on the runtime interfaces (A6, A11): VAD, diarization, events, emotion,
transcription, features. Each writes one analysis run and follows the re-run rule (BE C3); the
database session is closed while a model runs (BE M6)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from importlib.metadata import version
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from app.analysis import logic
from app.db.enums import Layer, ModelTask, Source
from app.db.models import Speaker, TranscriptWord
from app.jobs.params import StepParams
from app.ml import catalog
from app.ml.runners._common import MissingModel
from app.ml.runtime import (
    AudioInput,
    Diarization,
    Diarizer,
    EmotionClassifier,
    EventTagger,
    ModelRunner,
    Transcriber,
    Transcript,
    VoiceActivity,
)
from app.repositories import analysis as repo
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.workers.context import JobContext, JobFailed

EVENT_WINDOW_S = 3.0
EVENT_HOP_S = 1.5
EMOTION_MAX_S = 30.0
FEATURE_SECONDS = 600.0  # bpm, key and spectral statistics read the first 10 minutes


@contextmanager
def model_run(
    ctx: JobContext, kind: ModelTask, key: str, params: dict[str, Any]
) -> Iterator[tuple[ModelRunner, int]]:
    """Open a run for `key`, hold the model, and mark the run failed if the step fails."""
    reg = catalog.registry()
    try:
        with reg.use(key) as runner:
            with ctx.session() as db:
                mv = repo.model_version_id(db, runner.key, runner.revision, kind, runner.licence)
                run = repo.start_run(
                    db,
                    recording_id=ctx.require_recording().id,
                    job_id=ctx.job_id,
                    kind=kind,
                    model_version_id=mv,
                    params=params,
                )
                run_id = run.id
            try:
                yield runner, run_id
            except BaseException:
                with ctx.session() as db:
                    repo.fail_run(db, run_id)
                raise
    except MissingModel as exc:
        raise JobFailed(f"{exc}; run scripts/download-models.sh") from exc


def finish_run(ctx: JobContext, run_id: int, write: Callable[[Session], object]) -> None:
    """Write the results and promote the run in one transaction."""
    with ctx.session() as db:
        write(db)
        repo.make_current(db, run_id)


def _audio(ctx: JobContext, sr: int) -> np.ndarray:
    return media_audio.read_mono(ctx.canonical_path(), sr)


def _opts(ctx: JobContext) -> Any:
    return StepParams.model_validate(ctx.params).options


def run_vad(ctx: JobContext) -> None:
    opts = _opts(ctx)
    rec = ctx.require_recording()
    with model_run(ctx, ModelTask.vad, "silero-vad-6", {"threshold": opts.vad_threshold}) as (
        runner,
        run_id,
    ):
        assert isinstance(runner, VoiceActivity)
        ctx.progress(0.1, force=True)
        regions = runner.speech(_audio(ctx, runner.sample_rate), opts.vad_threshold)
        rows: list[dict[str, Any]] = [
            {
                "recording_id": rec.id,
                "layer": Layer.speech,
                "run_id": run_id,
                "source": Source.model,
                "start_s": r.start_s,
                "end_s": r.end_s,
                "label": "speech",
                "confidence": r.confidence,
                "attrs": {},
            }
            for r in regions
        ]
        finish_run(ctx, run_id, lambda db: repo.add_annotations(db, rows))
    speech = sum(r.end_s - r.start_s for r in regions)
    ctx.summary = f"Found {len(regions)} speech regions ({speech:.0f} s of speech)."
    ctx.result = {"regions": len(regions), "speech_s": speech}


def write_diarization(db: Session, recording_id: int, run_id: int, result: Diarization) -> int:
    stats = logic.speaker_stats(result.turns)
    ids: dict[str, int] = {}
    for label in sorted(stats):
        if label not in result.embeddings:
            raise JobFailed(f"no voice embedding for {label}; diarization output is incomplete")
        seconds, count = stats[label]
        speaker = Speaker(
            recording_id=recording_id,
            run_id=run_id,
            local_label=label,
            embedding=result.embeddings[label],
            speech_s=seconds,
            segment_count=count,
        )
        db.add(speaker)
        db.flush()
        ids[label] = speaker.id
    rows = [
        {
            "recording_id": recording_id,
            "layer": Layer.speaker,
            "run_id": run_id,
            "source": Source.model,
            "start_s": t.start_s,
            "end_s": t.end_s,
            "label": t.speaker,
            "speaker_id": ids[t.speaker],
            "attrs": {},
        }
        for t in result.turns
    ]
    rows += [
        {
            "recording_id": recording_id,
            "layer": Layer.overlap,
            "run_id": run_id,
            "source": Source.model,
            "start_s": o.start_s,
            "end_s": o.end_s,
            "label": "overlap",
            "attrs": {},
        }
        for o in result.overlaps
    ]
    repo.add_annotations(db, rows)
    _move_to_speakers(
        db, recording_id, [(t.start_s, t.end_s, ids[t.speaker]) for t in result.turns]
    )
    return len(ids)


def _move_to_speakers(
    db: Session, recording_id: int, turns: list[tuple[float, float, int]]
) -> None:
    """Point the transcript and emotion marks of earlier runs at the new speakers. Left alone they
    keep the old ones alive, and every person is listed twice. Hand-edited marks keep theirs."""
    marks = repo.of_models(db, recording_id, [Layer.transcript, Layer.emotion])
    if not marks:
        return
    words = repo.words_of(db, [m.id for m in marks])
    for item, speaker_id in zip(marks, logic.assign_speakers(marks, turns), strict=True):
        item.speaker_id = speaker_id
    for word, speaker_id in zip(words, logic.assign_speakers(words, turns), strict=True):
        word.speaker_id = speaker_id
    db.flush()


def run_diarization(ctx: JobContext) -> None:
    opts = _opts(ctx)
    rec = ctx.require_recording()
    params = {
        "num_speakers": opts.num_speakers,
        "min_speakers": opts.min_speakers,
        "max_speakers": opts.max_speakers,
    }
    with model_run(
        ctx, ModelTask.diarization, "pyannote/speaker-diarization-community-1", params
    ) as (runner, run_id):
        assert isinstance(runner, Diarizer)
        ctx.progress(0.05, force=True)
        result = runner.diarize(_audio(ctx, runner.sample_rate), **params)
        ctx.progress(0.9, force=True)
        count: list[int] = []
        finish_run(
            ctx, run_id, lambda db: count.append(write_diarization(db, rec.id, run_id, result))
        )
    overlap = sum(o.end_s - o.start_s for o in result.overlaps)
    ctx.summary = f"Found {count[0]} speakers in {len(result.turns)} turns" + (
        f", {overlap:.0f} s of overlapping speech." if overlap else "."
    )
    ctx.result = {"speakers": count[0], "turns": len(result.turns), "overlap_s": overlap}


def run_events(ctx: JobContext) -> None:
    opts = _opts(ctx)
    rec = ctx.require_recording()
    with model_run(
        ctx, ModelTask.events, "mispeech/ced-base", {"threshold": opts.event_threshold}
    ) as (
        runner,
        run_id,
    ):
        assert isinstance(runner, EventTagger)
        path = ctx.canonical_path()
        duration = rec.duration_s or 0.0
        spans = logic.windows(duration, EVENT_WINDOW_S, EVENT_HOP_S)
        scored = []
        for i, span in enumerate(spans):
            chunk = media_audio.read_mono(path, runner.sample_rate, span.start_s, span.end_s)
            if chunk.size < runner.sample_rate // 4:
                continue
            scored.append(logic.Window(span.start_s, span.end_s, runner.tag_window(chunk)))
            ctx.progress(i / max(1, len(spans)))
        events = logic.merge_events(scored, opts.event_threshold)
        rows = [
            {
                "recording_id": rec.id,
                "layer": Layer.event,
                "run_id": run_id,
                "source": Source.model,
                "start_s": e.start_s,
                "end_s": e.end_s,
                "label": e.label,
                "confidence": min(1.0, max(0.0, e.confidence)),
                "attrs": {},
            }
            for e in events
        ]
        finish_run(ctx, run_id, lambda db: repo.add_annotations(db, rows))
    top = sorted(
        {e.label for e in events},
        key=lambda lbl: -max(e.confidence for e in events if e.label == lbl),
    )[:5]
    ctx.summary = f"Tagged {len(events)} sound events" + (
        f" (mostly {', '.join(top)})." if top else "."
    )
    ctx.result = {"events": len(events), "top": top}


def run_emotion(ctx: JobContext) -> None:
    rec = ctx.require_recording()
    with ctx.session() as db:
        turns = repo.turns_of_current(db, rec.id, Layer.speaker) or repo.turns_of_current(
            db, rec.id, Layer.speech
        )
        looked = any(
            repo.current_run(db, rec.id, kind) for kind in (ModelTask.vad, ModelTask.diarization)
        )
    if not turns:
        if not looked:
            raise JobFailed(
                "emotion needs speaker turns or speech regions: run diarization or VAD first"
            )
        ctx.summary = "No speech in this recording, so there is no emotion to classify."
        ctx.result = {"segments": 0}
        return
    with model_run(ctx, ModelTask.emotion, "emotion2vec/emotion2vec_plus_large", {}) as (
        runner,
        run_id,
    ):
        assert isinstance(runner, EmotionClassifier)
        spans = logic.emotion_spans(turns, runner.min_seconds, EMOTION_MAX_S)
        path = ctx.canonical_path()
        rows: list[dict[str, Any]] = []
        for i, (start, end, speaker_id) in enumerate(spans):
            audio = media_audio.read_mono(path, runner.sample_rate, start, end)
            emo = runner.classify(audio)
            rows.append(
                {
                    "recording_id": rec.id,
                    "layer": Layer.emotion,
                    "run_id": run_id,
                    "source": Source.model,
                    "start_s": start,
                    "end_s": end,
                    "label": emo.label,
                    "speaker_id": speaker_id,
                    "confidence": min(1.0, max(0.0, emo.confidence)),
                    "attrs": {"scores": emo.scores},
                }
            )
            ctx.progress(i / max(1, len(spans)))
        finish_run(ctx, run_id, lambda db: repo.add_annotations(db, rows))
    short = sum(1 for t0, t1, _ in turns if t1 - t0 < runner.min_seconds)
    ctx.summary = f"Classified emotion in {len(rows)} segments" + (
        f"; {short} turns too short to judge." if short else "."
    )
    ctx.result = {"segments": len(rows)}


def write_transcript(db: Session, recording_id: int, run_id: int, transcript: Transcript) -> int:
    turns = repo.turns_of_current(db, recording_id, Layer.speaker)
    seg_speakers = logic.assign_speakers(transcript.segments, turns)
    rows = [
        {
            "recording_id": recording_id,
            "layer": Layer.transcript,
            "run_id": run_id,
            "source": Source.model,
            "start_s": seg.start_s,
            "end_s": seg.end_s,
            "label": seg.text,
            "speaker_id": spk,
            "attrs": {"language": transcript.language, "model": transcript.model_key},
        }
        for seg, spk in zip(transcript.segments, seg_speakers, strict=True)
    ]
    ids = repo.add_annotations(db, rows)
    words = 0
    for ann_id, seg in zip(ids, transcript.segments, strict=True):
        word_speakers = logic.assign_speakers(seg.words, turns)
        for idx, (w, spk) in enumerate(zip(seg.words, word_speakers, strict=True)):
            db.add(
                TranscriptWord(
                    annotation_id=ann_id,
                    idx=idx,
                    start_s=w.start_s,
                    end_s=w.end_s,
                    word=w.word,
                    confidence=w.confidence,
                    speaker_id=spk,
                )
            )
            words += 1
    db.flush()
    return words


def _transcribe_with(ctx: JobContext, key: str, language: str | None) -> tuple[Transcript, int]:
    rec = ctx.require_recording()
    with model_run(ctx, ModelTask.transcription, key, {"language": language}) as (runner, run_id):
        assert isinstance(runner, Transcriber)
        ctx.progress(0.05, force=True)
        transcript = runner.transcribe(
            AudioInput(_audio(ctx, runner.sample_rate), ctx.canonical_path(), language)
        )
        counts: list[int] = []
        finish_run(
            ctx, run_id, lambda db: counts.append(write_transcript(db, rec.id, run_id, transcript))
        )
    return transcript, counts[0]


def run_transcription(ctx: JobContext) -> None:
    """Parakeet (or OpenTranscribe when configured), Whisper turbo when the language or a load
    failure rules Parakeet out; words get speakers from the diarization turns (A11)."""
    language = _opts(ctx).language
    errors: list[str] = []
    for key in catalog.transcriber_order(ctx.settings, language):
        try:
            transcript, words = _transcribe_with(ctx, key, language)
        except (JobFailed, ImportError, OSError, RuntimeError) as exc:
            errors.append(f"{key}: {exc}")
            continue
        text = " ".join(s.text for s in transcript.segments)
        preview = text[:200] + ("..." if len(text) > 200 else "")
        ctx.summary = (
            f"Transcribed {len(transcript.segments)} segments, {words} words with {key}"
            + (f": {preview}" if preview else ".")
        )
        ctx.result = {"segments": len(transcript.segments), "words": words, "model": key}
        return
    raise JobFailed("transcription failed: " + "; ".join(errors))


def run_features(ctx: JobContext) -> None:
    import librosa

    rec = ctx.require_recording()
    path = ctx.canonical_path()
    with ctx.session() as db:
        mv = repo.model_version_id(
            db,
            "ffmpeg-ebur128+librosa",
            f"librosa-{version('librosa')}",
            ModelTask.features,
            "LGPL/ISC",
        )
        run_id = repo.start_run(
            db,
            recording_id=rec.id,
            job_id=ctx.job_id,
            kind=ModelTask.features,
            model_version_id=mv,
            params={},
        ).id
    try:
        loud = ffmpeg.loudness(path)
        ctx.progress(0.4, force=True)
        sr = 22050
        y = media_audio.read_mono(path, sr, 0.0, FEATURE_SECONDS)
        tempo, _beats = librosa.beat.beat_track(y=y, sr=sr)
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr).mean(axis=1)
        spectral = {
            "analysed_seconds": round(y.size / sr, 2),
            "centroid_hz": float(librosa.feature.spectral_centroid(y=y, sr=sr).mean()),
            "bandwidth_hz": float(librosa.feature.spectral_bandwidth(y=y, sr=sr).mean()),
            "rolloff_hz": float(librosa.feature.spectral_rolloff(y=y, sr=sr).mean()),
            "zero_crossing_rate": float(librosa.feature.zero_crossing_rate(y).mean()),
            "rms": float(librosa.feature.rms(y=y).mean()),
        }
    except BaseException:
        with ctx.session() as db:
            repo.fail_run(db, run_id)
        raise
    bpm = float(np.atleast_1d(tempo)[0])
    key = estimate_key(chroma)
    values = {
        "loudness_lufs": loud.integrated_lufs,
        "true_peak_dbtp": loud.true_peak_dbtp,
        "loudness_range_lu": loud.range_lu,
        "bpm": bpm,
        "key": key,
        "spectral": spectral,
    }
    finish_run(ctx, run_id, lambda db: repo.upsert_features(db, rec.id, run_id, values))
    lufs = f"{loud.integrated_lufs:.1f} LUFS" if loud.integrated_lufs is not None else "silent"
    ctx.summary = (
        f"Loudness {lufs}, true peak {loud.true_peak_dbtp} dBTP, about {bpm:.0f} BPM, key {key}."
    )
    ctx.result = {k: v for k, v in values.items() if k != "spectral"}


_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
_NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def estimate_key(chroma: np.ndarray) -> str:
    """Krumhansl-Schmuckler key estimate from a mean chroma vector."""
    best = ("C major", -2.0)
    for shift in range(12):
        for profile, mode in ((_MAJOR, "major"), (_MINOR, "minor")):
            r = float(np.corrcoef(np.roll(profile, shift), chroma)[0, 1])
            if np.isfinite(r) and r > best[1]:
                best = (f"{_NOTES[shift]} {mode}", r)
    return best[0]
