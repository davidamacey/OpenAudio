"""What an analysis job found, as rows for the database. Nothing here opens a session or a file.

Each slot has one reader. `NOT_KEPT` names every field of the contract's `Analysis` that none of them
uses, and why; a test compares both with the contract, so a new field needs a decision.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Final

import numpy as np

from app.analysis import logic
from app.analysis.language_routing import smooth, vote
from app.analysis.voice import Measurement, VoiceTrack, summarize
from app.db.enums import Layer
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import TurnWindow
from app.engine.capability import CODE
from app.ml.runtime import Diarization, Span, Transcript

_NO_STEP: Final = "no step asks for it yet"
_OF_THE_ENGINE: Final = "a measurement of the engine's own work"
NOT_KEPT: Final[dict[str, str]] = {
    "Analysis.embeddings": _NO_STEP,
    "Analysis.sound_spans": _NO_STEP,
    "TurnVoice.id": "a joined job answers for the turns of its first request; the time finds the speaker",
    "TurnVoice.speaker": "the name we sent; the time finds the speaker",
    "Delivery.words_per_minute": "only of a job with the transcript, so measuring again would lose it",
    "Delivery.pause_s": "no figure of a speaker: it depends on how the speech is cut into turns",
    "Delivery.loudness_delta_db": "a turn against its own speaker, so a speaker has none",
    "TurnVoice.speech_over_noise_db": "the report has the median; no layer shows one per turn",
    "SoundEvent.speaker": "only a job that finds the speakers itself names them",
    "LanguageWindow.id": "a language belongs to a time, not to a speaker",
    "QualityWindow.id": "no window is named for it, so there is one entry, of the whole recording",
    "QualityWindow.start_s": "the start of the recording",
    "QualityWindow.end_s": "the end of the recording",
    "NoiseReport.windows": "no table for it yet",
    "AnalysisSlotReport.message": "text for a log; the reason is kept",
    "AnalysisSlotReport.seconds": _OF_THE_ENGINE,
    "AnalysisSlotReport.transfer": _OF_THE_ENGINE,
    "AnalysisSlotReport.failed_windows": "the count is kept",
    "AnalysisSlotReport.windows_silent": "only of the embeddings, which no step asks for yet",
    "AnalysisSlotReport.silent_windows": "only of the embeddings, which no step asks for yet",
    "AnalysisSlotReport.band_limited": "no page says yet that a recording has no high sounds",
    "AnalysisModel.repository": "the model set's name and revision identify it",
    "ScoreTable.slot": "only events have a table",
}

# What the emotion model says besides emotions: a scale each, not a label to choose from.
_DIMENSIONS: Final = frozenset({"arousal", "valence", "dominance"})
# The lowest score that names an emotion. The engine scales every score so that 0.5 is the threshold the model
# decides by. The model has no class for a calm voice, so below this a turn has no emotion to name.
EMOTION_THRESHOLD: Final = 0.5
# The label of a loud sound that is none of the named events.
_LOUD: Final = "loud_sound"
# The measures of the sound quality model, in the order it gives them.
SOUND_QUALITY: Final = ("enjoyment", "usefulness", "complexity", "production_quality")
# How much of a turn the engine's voice report covers at most (`VoiceReport` in the contract).
REPORT_MAX_S: Final = 60.0

# Reasons of this app beside the contract's own: the slot's answer breaks the contract, or its report
# is not there at all.
MALFORMED: Final = "malformed_result"
NO_REPORT: Final = "no_report"
_STATES: Final = {
    pb.ANALYSIS_SLOT_STATE_DONE: "done",
    pb.ANALYSIS_SLOT_STATE_PARTIAL: "partial",
    pb.ANALYSIS_SLOT_STATE_SKIPPED: "skipped",
    pb.ANALYSIS_SLOT_STATE_FAILED: "failed",
}


@dataclass(frozen=True)
class SlotEnd:
    """How the engine ended a slot, in its own words; `MALFORMED` and `NO_REPORT` are ours."""

    slot: str
    state: str  # `done`, `partial`, `skipped` or `failed`
    reason: str | None  # its code, exactly when the state is not `done`
    model: pb.AnalysisModel | None = None
    windows: int = 0
    windows_failed: int = 0

    @property
    def has_result(self) -> bool:
        return self.state in ("done", "partial")


@dataclass(frozen=True)
class Found:
    """The results of one part of a job: annotation rows without their recording, run and speaker, what
    else the run keeps, the scores of every window, and a sentence for the job. Of the speech parts and
    the voice measures, what was found, whose rows depend on what is stored. Of the sound quality, its
    four scores."""

    said: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    scores: pb.ScoreTable | None = None
    speakers: Diarization | None = None
    transcript: Transcript | None = None
    # Measured turns, which become a summary of each speaker once it is known whose they are.
    voices: Sequence[tuple[Span, Measurement]] | None = None
    quality: dict[str, float] | None = None

    @property
    def count(self) -> int:
        if self.voices is not None:
            return len(self.voices)
        if self.speakers is not None:
            return len(self.speakers.turns)
        if self.quality is not None:
            return len(self.quality)
        return len(self.rows if self.transcript is None else self.transcript.segments)


def slot_end(report: pb.AnalysisSlotReport) -> SlotEnd:
    """The one place that reads a slot's state."""
    state, reason = _STATES.get(report.state), report.reason
    if state is None:
        state, reason = "failed", MALFORMED
    elif not CODE.fullmatch(reason):
        reason = "internal"
    return SlotEnd(
        slot=report.slot,
        state=state,
        reason=None if state == "done" else reason,
        model=report.model if report.HasField("model") else None,
        windows=report.windows,
        windows_failed=report.windows_failed,
    )


def slot_ends(analysis: pb.Analysis) -> dict[str, SlotEnd]:
    return {report.slot: slot_end(report) for report in analysis.slots}


def score_declaration(table: pb.ScoreTable) -> dict[str, Any] | None:
    """What the engine says of a table's names and of its rule, in the form of `analysis.event_rule`; the
    one place that reads it. None: nothing, as every engine before contract 1.13. `ValueError` for a rule
    that does not fit its table."""
    names, kind = table.label_names, table.events_from_scores
    if not names and not kind:
        return None
    said: dict[str, Any] = {"shown_names": names == pb.SCORE_LABELS_SHOWN, "rule": None}
    if kind == pb.EVENTS_FROM_SCORES_NOT_REPRODUCIBLE:
        return said
    if kind != pb.EVENTS_FROM_SCORES_WINDOW_RULE:  # not stated, or newer than this server
        return said | {"rule": {"events_from_scores": kind}}
    rule = table.window_rule
    on, off = list(rule.on), list(rule.off)
    if not len(on) == len(off) == len(set(table.labels)) == len(table.labels):
        raise ValueError(
            f"a rule of {len(on)} and {len(off)} limits for {len(table.labels)} labels"
        )
    numbers = [*on, *off, rule.off_of_on, rule.step_s, rule.audio_s]
    if not all(map(math.isfinite, numbers)) or rule.step_s <= 0:
        raise ValueError("a rule with a number that is none, or without a step")
    one_for_all = np.full(len(on), on[:1] or 0, np.float32)
    return said | {
        "rule": {
            "off_of_on": rule.off_of_on,
            "gap_steps": rule.gap_steps,
            "min_steps": rule.min_steps,
            "offset_ms": rule.offset_ms,
            "label_thresholds": on != one_for_all.tolist()
            or off != (one_for_all * np.float32(rule.off_of_on)).tolist(),
            # What WINDOW_RULE means; another way to make events is another value of the contract's enum.
            "steps_per_window": 1,
            "median_steps": 1,
            "same_name_join": False,
            "whole_step_times": True,
            "fp16_peak": True,
            "order": "start, label",
        },
        "run": {"on": on, "off": off, "step_s": rule.step_s, "audio_s": rule.audio_s},
    }


def _share(value: float) -> float:
    return min(1.0, max(0.0, value))


def _row(
    layer: Layer, start_s: float, end_s: float, label: str | None, **more: Any
) -> dict[str, Any]:
    row: dict[str, Any] = {"layer": layer, "start_s": start_s, "end_s": end_s, "label": label}
    return {**row, "confidence": None, "attrs": {}, **more}


def _events(analysis: pb.Analysis, _windows: Sequence[TurnWindow]) -> Found:
    rows = [
        _row(Layer.event, e.start_s, e.end_s, e.label, confidence=_share(e.score))
        for e in analysis.events
    ]
    best: dict[str, float] = {}
    for e in analysis.events:
        best[e.label] = max(best.get(e.label, 0.0), e.score)
    top = sorted(best, key=lambda label: -best[label])[:5]
    return Found(
        said=f"Tagged {len(rows)} sound events" + (f" (mostly {', '.join(top)})." if top else "."),
        rows=rows,
        scores=next(iter(analysis.scores), None),
    )


def _emotion(analysis: pb.Analysis, _windows: Sequence[TurnWindow]) -> Found:
    # The engine's own spans: a joined job answers for the turns of its first request, which may have
    # been edited since.
    rows: list[dict[str, Any]] = []
    unscored = unclear = 0
    for turn in analysis.turns:
        unscored += turn.affect_unscored != pb.AFFECT_UNSCORED_UNSPECIFIED
        scores = {s.label: s.score for s in turn.affect}
        emotions = {label: score for label, score in scores.items() if label not in _DIMENSIONS}
        if not emotions:
            continue
        label = min(emotions, key=lambda k: (-emotions[k], k))  # of two equal ones, by name
        clear = emotions[label] >= EMOTION_THRESHOLD
        unclear += not clear
        rows.append(
            _row(
                Layer.emotion,
                turn.start_s,
                turn.end_s,
                label if clear else None,
                confidence=_share(emotions[label]) if clear else None,
                attrs={"scores": scores},
            )
        )
    said = [f"Classified emotion in {len(rows) - unclear} segments"]
    if unclear:
        said.append(f"{unclear} showed no clear emotion")
    if unscored:
        said.append(f"{unscored} had too little clear speech to judge")
    return Found(
        said="; ".join(said) + ".",
        rows=rows,
        params={"unscored": unscored, "unclear": unclear},
    )


def _language(analysis: pb.Analysis, windows: Sequence[TurnWindow]) -> Found:
    """The spans transcription is routed by, from the engine's windows, by the rules of
    `language_routing`."""
    speech = logic.merged_spans([(w.start_s, w.end_s, None) for w in windows])
    scored = [
        (w.start_s, w.end_s, {s.label: s.score for s in w.languages})
        for w in analysis.languages
        if w.languages
    ]
    spans = smooth(vote(speech, scored))
    seconds: dict[str, float] = defaultdict(float)
    for s in spans:
        seconds[s.language] += s.end_s - s.start_s
    heard = sorted(seconds.items(), key=lambda kv: -kv[1])
    langs = ", ".join(f"{lang} ({sec:.0f} s)" for lang, sec in heard)
    return Found(
        said=f"Languages spoken: {langs}." if langs else "No language could be identified.",
        rows=[
            _row(
                Layer.language,
                s.start_s,
                s.end_s,
                s.language,
                confidence=round(_share(s.confidence), 4),
                attrs={"scores": dict(s.scores)},
            )
            for s in spans
        ],
    )


def _noise(analysis: pb.Analysis, _windows: Sequence[TurnWindow]) -> Found:
    noise = analysis.noise
    report: dict[str, Any] = {"pauses_muted": noise.pauses_muted}
    if noise.HasField("background_db"):
        report["background_db"] = noise.background_db
    if noise.HasField("speech_over_noise_db"):
        report["speech_over_noise_db"] = noise.speech_over_noise_db
    # A loud sound with a name is already a row of the events.
    rows = [
        _row(
            Layer.event,
            s.start_s,
            s.end_s,
            "Loud sound",
            attrs={"loudness_db": s.loudness_db, "over_background_db": s.over_background_db},
        )
        for s in analysis.loud_sounds
        if s.label == _LOUD
    ]
    if noise.pauses_muted:
        said = "The pauses are cut to silence, so the noise under the voice is unknown"
    elif "background_db" in report:
        said = f"Background noise at {noise.background_db:.0f} LUFS"
        if "speech_over_noise_db" in report:
            said += f", speech {noise.speech_over_noise_db:.0f} dB above it"
    else:
        said = "No pause to measure the background noise in"
    loud = f"; {len(rows)} loud sounds without a name." if rows else "."
    return Found(said=said + loud, rows=rows, params={"noise": report})


def _voice(analysis: pb.Analysis, _windows: Sequence[TurnWindow]) -> Found:
    voices = []
    for turn in analysis.turns:
        measured = _measurement(turn)
        if measured is not None:
            voices.append((Span(turn.start_s, turn.end_s), measured))
    if not voices:
        return Found("No voice could be measured.", voices=[])
    pitch = summarize([m for _, m in voices]).f0_median_hz
    heard = f"median pitch {pitch:.0f} Hz" if pitch is not None else "no clear pitch"
    return Found(
        f"Measured the voice in {len(voices)} turns ({heard} over all speech).", voices=voices
    )


def _measurement(turn: pb.TurnVoice) -> Measurement | None:
    """A turn's measures as `voice.summarize` takes them. A field that is not set is unknown. None when
    even the voiced share is: the turn was too short or silent, or its time was up."""
    report, delivery = turn.voice, turn.delivery

    def known(of: pb.VoiceReport | pb.Delivery, name: str) -> float | None:
        if not of.HasField(name):
            return None
        value = float(getattr(of, name))
        if not math.isfinite(value):
            raise ValueError(f"a voice measure that is no number: {name}")
        return value

    share = known(report, "voiced_share")
    if share is None:
        return None
    if not (0 <= turn.start_s < turn.end_s and math.isfinite(turn.end_s) and 0 <= share <= 1):
        raise ValueError(f"a voice from {turn.start_s} to {turn.end_s}, voiced for {share} of it")
    length_s = turn.end_s - turn.start_s
    measured_s = min(length_s, REPORT_MAX_S)
    voiced_s = share * measured_s
    return Measurement(
        VoiceTrack(
            pitch_hz=[known(delivery, "pitch_hz")],
            f1_hz=[known(report, "f1_hz")],
            f2_hz=[known(report, "f2_hz")],
            f3_hz=[known(report, "f3_hz")],
        ),
        value_s=voiced_s,
        voiced_s=voiced_s,
        measured_s=measured_s,
        pitch_min_hz=known(report, "pitch_min_hz"),
        pitch_max_hz=known(report, "pitch_max_hz"),
        hnr_db=known(report, "hnr_db"),
        jitter=known(report, "jitter"),
        shimmer=known(report, "shimmer"),
        pitch_spread_st=known(delivery, "pitch_spread_st"),
        length_s=length_s,
        loudness_db=known(delivery, "loudness_db"),
    )


def _sound_quality(analysis: pb.Analysis, _windows: Sequence[TurnWindow]) -> Found:
    if len(analysis.quality) != 1:
        raise ValueError(f"{len(analysis.quality)} ratings of one recording")
    scores = {s.label: s.score for s in analysis.quality[0].scores}
    if scores.keys() != set(SOUND_QUALITY) or not all(map(math.isfinite, scores.values())):
        raise ValueError("a rating without its four scores")
    rated = ", ".join(f"{name.replace('_', ' ')} {scores[name]:.1f}" for name in SOUND_QUALITY)
    return Found(f"Sound quality, about 1 to 10 each: {rated}.", quality=scores)


_READERS: Final[Mapping[str, Callable[[pb.Analysis, Sequence[TurnWindow]], Found]]] = {
    "events": _events,
    "affect": _emotion,
    "language": _language,
    "noise": _noise,
    "delivery": _voice,
    "quality": _sound_quality,
}


def read_slot(end: SlotEnd, analysis: pb.Analysis, windows: Sequence[TurnWindow]) -> Found:
    """The results of a slot that has some. `ValueError` when the database could not take them: one
    slot must not cost the others theirs."""
    if end.model is None:
        raise ValueError("a result without the model that made it")
    found = _READERS[end.slot](analysis, windows)
    counts = {"windows": end.windows, "windows_failed": end.windows_failed}
    how = {
        "device": end.model.device,
        "precision": end.model.precision,
        "rules_version": end.model.rules_version,
    }
    for row in found.rows:
        _check(row)
    _check_json(found.params)
    return replace(found, params={**counts, **how, **found.params})


def _check(row: Mapping[str, Any]) -> None:
    """What `annotations` asks of a row (`valid_span`), before it is sent there."""
    start_s, end_s = row["start_s"], row["end_s"]
    if not (0 <= start_s < end_s and math.isfinite(end_s)):
        raise ValueError(f"{row['layer'].value} from {start_s} to {end_s}")
    _check_json([row["label"], row["attrs"]])


def _check_json(value: Any) -> None:
    """PostgreSQL's jsonb has no NaN or infinity, and none of its text a NUL."""
    if "\\u0000" in json.dumps(value, allow_nan=False):
        raise ValueError("a NUL character")
