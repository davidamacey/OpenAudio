"""Language per segment and transcription routed by it (understanding plan 3.4, A5).

The language step scores 3 s windows of speech every second (SpeechBrain VoxLingua107) and stores one
`language` annotation per stretch of one language. Transcription with no language given then takes
the single language found as its hint, or, with several, transcribes each stretch with the model
that knows its language (Parakeet for its 25, Whisper for the rest), the language forced, and merges
the segments by time with `attrs.language` on each. OpenTranscribe as the provider is unchanged.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Any

from app.analysis.language_routing import Chunk, LangSpan, plan_chunks, smooth, vote, window_plan
from app.db.enums import Layer, ModelTask, Source
from app.ml import catalog
from app.ml.runners.parakeet import LANGUAGES as PARAKEET_LANGUAGES
from app.ml.runtime import AudioInput, LanguageIdentifier, Segment, Transcriber, Transcript, Word
from app.repositories import analysis as repo
from app.sound import audio as media_audio
from app.workers.context import JobContext, JobFailed
from app.workers.handlers.analysis import (
    finish_run,
    model_run,
    step_options,
    try_models,
    write_transcript,
)
from app.workers.handlers.measures import speech_turns

PARAKEET = "nvidia/parakeet-tdt-0.6b-v3"
WHISPER = "openai/whisper-large-v3-turbo"


def _segments(turns: list[tuple[float, float, int | None]]) -> list[tuple[float, float]]:
    """Speech stretches with overlaps (two speakers at once) joined."""
    out: list[tuple[float, float]] = []
    for start, end, _ in sorted(turns):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def run_language(ctx: JobContext) -> None:
    rec = ctx.require_recording()
    turns, looked = speech_turns(ctx)
    if not turns:
        if not looked:
            raise JobFailed("language needs speech regions: run VAD or diarization first")
        ctx.summary = "No speech in this recording, so there is no language to identify."
        ctx.result = {"languages": {}}
        return
    segments = _segments(turns)
    path = ctx.canonical_path()
    with model_run(ctx, ModelTask.language, catalog.LANGUAGE_KEY, {}) as (runner, run_id):
        assert isinstance(runner, LanguageIdentifier)
        sr = runner.sample_rate
        scored: list[tuple[float, float, dict[str, float]]] = []
        for i, (seg_start, seg_end) in enumerate(segments):
            audio = media_audio.read_mono(path, sr, seg_start, seg_end)
            for a, b in window_plan([(seg_start, seg_end)], min_s=runner.min_seconds):
                piece = audio[int((a - seg_start) * sr) : int((b - seg_start) * sr)]
                if piece.size >= int(runner.min_seconds * sr):
                    scored.append((a, b, runner.identify(piece).scores))
            ctx.progress(i / max(1, len(segments)))
        spans = smooth(vote(segments, scored))
        rows = [
            {
                "recording_id": rec.id,
                "layer": Layer.language,
                "run_id": run_id,
                "source": Source.model,
                "start_s": s.start_s,
                "end_s": s.end_s,
                "label": s.language,
                "confidence": round(min(1.0, max(0.0, s.confidence)), 4),
                "attrs": {"scores": dict(s.scores)},
            }
            for s in spans
        ]
        finish_run(ctx, run_id, lambda db: repo.add_annotations(db, rows))
    seconds: dict[str, float] = defaultdict(float)
    for s in spans:
        seconds[s.language] += s.end_s - s.start_s
    langs = ", ".join(
        f"{lang} ({sec:.0f} s)" for lang, sec in sorted(seconds.items(), key=lambda kv: -kv[1])
    )
    ctx.summary = f"Languages spoken: {langs}." if langs else "No language could be identified."
    ctx.result = {"languages": {k: round(v, 1) for k, v in seconds.items()}, "spans": len(spans)}


def _language_spans(ctx: JobContext) -> list[LangSpan]:
    rec = ctx.require_recording()
    with ctx.session() as db:
        rows = repo.layer_rows(db, rec.id, [Layer.language])
    return [
        LangSpan(a, b, label, float(conf or 0.0), attrs.get("scores", {}))
        for _layer, a, b, label, conf, _spk, attrs in rows
        if label
    ]


def _transcribe_whole(ctx: JobContext, key: str, language: str | None) -> tuple[Transcript, int]:
    rec = ctx.require_recording()
    with model_run(ctx, ModelTask.transcription, key, {"language": language}) as (runner, run_id):
        assert isinstance(runner, Transcriber)
        ctx.progress(0.05, force=True)
        path = ctx.canonical_path()
        transcript = runner.transcribe(
            AudioInput(media_audio.read_mono(path, runner.sample_rate), path, language)
        )
        counts: list[int] = []
        finish_run(
            ctx, run_id, lambda db: counts.append(write_transcript(db, rec.id, run_id, transcript))
        )
    return transcript, counts[0]


def _shift(segments: list[Segment], offset: float, language: str) -> list[Segment]:
    return [
        replace(
            seg,
            start_s=seg.start_s + offset,
            end_s=seg.end_s + offset,
            words=[
                Word(w.start_s + offset, w.end_s + offset, w.word, w.confidence) for w in seg.words
            ],
            language=language,
        )
        for seg in segments
    ]


def _transcribe_chunks(ctx: JobContext, chunks: list[Chunk]) -> tuple[Transcript, int, str]:
    """One run over every chunk; the run's model is the one that heard the most audio and the other
    is held beside it (Parakeet 3 GB and Whisper 5 GB fit the 11 GB plan together)."""
    rec = ctx.require_recording()
    path = ctx.canonical_path()
    time_by_key: dict[str, float] = defaultdict(float)
    for c in chunks:
        time_by_key[c.model_key] += c.end_s - c.start_s
    primary = max(time_by_key, key=lambda k: time_by_key[k])
    plan = [
        {
            "start_s": round(c.start_s, 2),
            "end_s": round(c.end_s, 2),
            "language": c.language,
            "model": c.model_key,
        }
        for c in chunks
    ]
    reg = catalog.registry()
    with model_run(ctx, ModelTask.transcription, primary, {"routing": plan}) as (first, run_id):
        segments: list[Segment] = []
        for i, chunk in enumerate(chunks):
            keys = [chunk.model_key] + ([WHISPER] if chunk.model_key != WHISPER else [])

            def attempt(key: str, chunk: Chunk = chunk) -> list[Segment]:
                with reg.use(key) as runner:
                    assert isinstance(runner, Transcriber)
                    audio = media_audio.read_mono(
                        path, runner.sample_rate, chunk.start_s, chunk.end_s
                    )
                    out = runner.transcribe(AudioInput(audio, path, chunk.language))
                return _shift(out.segments, chunk.start_s, chunk.language)

            _key, found = try_models(keys, attempt)
            segments += found
            ctx.progress(0.05 + 0.9 * i / len(chunks))
        transcript = Transcript(
            language=None, segments=sorted(segments, key=lambda s: s.start_s), model_key=first.key
        )
        counts: list[int] = []
        finish_run(
            ctx, run_id, lambda db: counts.append(write_transcript(db, rec.id, run_id, transcript))
        )
    return transcript, counts[0], primary


def _report(
    ctx: JobContext, transcript: Transcript, words: int, how: str, extra: dict[str, Any]
) -> None:
    text = " ".join(s.text for s in transcript.segments)
    preview = text[:200] + ("..." if len(text) > 200 else "")
    ctx.summary = f"Transcribed {len(transcript.segments)} segments, {words} words with {how}" + (
        f": {preview}" if preview else "."
    )
    ctx.result = {"segments": len(transcript.segments), "words": words, **extra}


def run_transcription(ctx: JobContext) -> None:
    """Parakeet (or OpenTranscribe when configured), Whisper turbo when the language or a load
    failure rules Parakeet out; words get speakers from the diarization turns (A11). With no
    language given, a current language run supplies the hint or the routing."""
    language = step_options(ctx).language
    if language is None and ctx.settings.transcription_provider == "local":
        spans = _language_spans(ctx)
        found = {s.language for s in spans}
        if len(found) == 1:
            language = found.pop()
        elif len(found) > 1:
            chunks = plan_chunks(
                spans, PARAKEET_LANGUAGES, parakeet_key=PARAKEET, whisper_key=WHISPER
            )
            if len({c.language for c in chunks}) > 1:
                transcript, words, primary = _transcribe_chunks(ctx, chunks)
                langs = sorted({c.language for c in chunks})
                _report(
                    ctx,
                    transcript,
                    words,
                    f"{len(chunks)} parts in {', '.join(langs)}",
                    {"model": primary, "languages": langs, "parts": len(chunks)},
                )
                return
            language = chunks[0].language
    key, (transcript, words) = try_models(
        catalog.transcriber_order(ctx.settings, language),
        lambda k: _transcribe_whole(ctx, k, language),
    )
    _report(ctx, transcript, words, key, {"model": key, "language": language})
