"""What the speech part of a job found: who speaks when, and what is said by whom.

Every word keeps the speaker the engine gave it. `SPEECH_NOT_KEPT` names every field of the contract's
speech results that is not used, and why; a test compares both with the contract.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from app.db.models.speakers import EMBEDDING_DIM
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_result import Found, SlotEnd
from app.ml.runtime import Diarization, Segment, Span, Transcript, Turn, Word

_OF_THE_ENGINE: Final = "how the engine worked; it changes no result we compare"
_NOT_ASKED: Final = "never asked for"
SPEECH_NOT_KEPT: Final[dict[str, str]] = {
    "JobResult.speaker_gender": _NOT_ASKED,
    "JobResult.waveform": _NOT_ASKED,
    "JobResult.stage_timings": _OF_THE_ENGINE,
    "JobResult.audio_duration_s": "ingest measured the recording",
    "JobResult.centroids_normalised": "a search compares directions, never lengths",
    "JobResult.analysis": "read by `analysis_result`",
    "JobResult.skipped_capabilities": "gender and word alignment, which are never asked for",
    "Overlap.count": "the regions are counted",
    "Overlap.duration_s": "the regions are added up",
    "Centroid.chunk_count": _OF_THE_ENGINE,
    "Centroid.speech_seconds": "the seconds of the turns are kept",
    "Provenance.diarization_provider": "the model's name and revision identify it",
    "Provenance.asr_provider": "the model's name and revision identify it",
    "Provenance.engine_version": "kept with every run (`understand`)",
    "Provenance.kernel_tier": _OF_THE_ENGINE,
    "Provenance.segmentation_math": _OF_THE_ENGINE,
    "Provenance.embedding_math": _OF_THE_ENGINE,
    "Provenance.embed_window_rule": _OF_THE_ENGINE,
    "Provenance.word_timing": "alignment is never asked for",
    "Provenance.asr_task": "always transcription",
    "Provenance.clock": "the engine reads the original file, whose second 0 is the player's",
}

# What a transcript was made with, by the start of the engine's model name: the result names no licence.
_LICENCES: Final[Sequence[tuple[str, str]]] = (
    ("avencera/speakrs-models", "CC-BY-4.0"),
    ("parakeet-", "CC-BY-4.0"),
    ("whisper-crisperwhisper", "CC-BY-NC-4.0"),
    ("whisper-distil-", "MIT"),
    ("whisper-large-v3-turbo", "MIT"),
    ("whisper-", "Apache-2.0"),
)
_UNKNOWN_LICENCE: Final = "not stated"
# A segment of one word may last no time at all; the database asks for some.
_MOMENT_S: Final = 0.01

# Why the recogniser is the one it is, when that is what anybody would expect.
_EXPECTED: Final = frozenset({"", "auto_speed", "user_choice"})


@dataclass(frozen=True)
class Notice:
    """Something a job did other than asked: a code for programs and `detail`, what it is about."""

    code: str
    detail: str = ""


def done(slot: str, provenance: pb.Provenance) -> SlotEnd:
    """The end of a speech part. The contract has no report for one: a job that could not do it fails."""
    name = provenance.asr_model if slot == "transcription" else provenance.diarization_model
    key, _, revision = name.partition("@")
    if not key or not revision:
        raise ValueError(f"{slot} without the model that made it")
    model = pb.AnalysisModel(id=key, revision=revision, licence=_licence(key))
    return SlotEnd(slot, "done", None, model=model)


def _licence(key: str) -> str:
    return next((said for start, said in _LICENCES if key.startswith(start)), _UNKNOWN_LICENCE)


def read_speakers(result: pb.JobResult) -> Found:
    """`ValueError` when the database could not take them."""
    turns = [Turn(r.start_s, r.end_s, r.speaker) for r in result.diarize_records]
    overlaps = [Span(r.start_s, r.end_s) for r in result.overlap.regions]
    for span in (*turns, *overlaps):
        _check(span)
    if not all(t.speaker for t in turns):
        raise ValueError("a turn without a speaker")
    _check_text([t.speaker for t in turns])
    voices = {c.label: list(c.vector) for c in result.centroids}
    for vector in voices.values():
        if len(vector) != EMBEDDING_DIM or not all(map(math.isfinite, vector)) or not any(vector):
            raise ValueError("a voiceprint that is none")
    speakers = {t.speaker for t in turns}
    shared = sum(o.end_s - o.start_s for o in overlaps)
    said = f"Found {len(speakers)} speakers in {len(turns)} turns"
    said += f", {shared:.0f} s of overlapping speech." if shared else "."
    silent = len(speakers - voices.keys())
    if silent:
        said += f" {silent} said too little for a voiceprint."
    return Found(
        said,
        params={"speakers_without_voiceprint": silent},
        speakers=Diarization(turns, overlaps, voices),
    )


def read_transcript(result: pb.JobResult, *, by_speaker: bool) -> Found:
    """`by_speaker`: speakers were looked for too, so each word has its own. `ValueError` when the
    database could not take it."""
    found = result.assigned_segments if by_speaker else result.segments
    segments = [_segment(s, by_speaker=by_speaker) for s in found if s.text.strip()]
    for segment in segments:
        _check(segment)
        for word in segment.words:
            _check(word, may_be_a_moment=True)
    _check_text([[s.text, s.speaker, [[w.word, w.speaker] for w in s.words]] for s in segments])
    key = result.provenance.asr_model.partition("@")[0]
    language = result.language or None
    words = sum(len(s.words) for s in segments)
    said = f"Transcribed {len(segments)} segments, {words} words with {key}"
    kept: dict[str, Any] = {
        "language": language,
        "routing_reason": result.provenance.asr_routing_reason,
        "warnings": list(result.provenance.asr_warnings),
    }
    _check_text(kept)
    return Found(
        said + (f" ({language})." if language else "."),
        params=kept,
        transcript=Transcript(language, segments, key),
    )


def notices(provenance: pb.Provenance) -> list[Notice]:
    """What the recogniser did other than asked, by the engine's codes."""
    why = provenance.asr_routing_reason
    found = [] if why in _EXPECTED else [Notice(why)]
    for warning in provenance.asr_warnings:
        code, _, detail = warning.partition(":")
        found.append(Notice(code, detail))
    return found


def speech_spans(result: pb.JobResult) -> list[tuple[float, float, int | None]]:
    """Where the engine itself found speech: its turns, else what it transcribed."""
    found: Sequence[Any] = result.diarize_records or result.segments or result.assigned_segments
    return [(s.start_s, s.end_s, None) for s in found if s.end_s > s.start_s]


def _segment(segment: pb.Segment | pb.AssignedSegment, *, by_speaker: bool) -> Segment:
    """Texts without the recogniser's spacing: this app joins words with a space."""
    words = [
        Word(w.start_s, w.end_s, w.word.strip(), _sure(w.probability), _name(w, by_speaker))
        for w in segment.words
        if w.word.strip()
    ]
    end_s = segment.end_s
    if end_s == segment.start_s:
        end_s += _MOMENT_S
    return Segment(
        segment.start_s, end_s, segment.text.strip(), words, None, _name(segment, by_speaker)
    )


def _name(of: Any, by_speaker: bool) -> str | None:
    return of.speaker or None if by_speaker else None


def _sure(probability: float) -> float:
    if not math.isfinite(probability):
        raise ValueError("a word without a probability")
    return min(1.0, max(0.0, probability))


def _check(span: Span, *, may_be_a_moment: bool = False) -> None:
    whole = 0 <= span.start_s <= span.end_s and math.isfinite(span.end_s)
    if not whole or (span.start_s == span.end_s and not may_be_a_moment):
        raise ValueError(f"speech from {span.start_s} to {span.end_s}")


def _check_text(value: Sequence[Any] | Mapping[str, Any]) -> None:
    if "\\u0000" in json.dumps(value):
        raise ValueError("a NUL character")
