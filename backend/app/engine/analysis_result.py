"""What an analysis job found, as rows for the database. Nothing here opens a session or a file.

Each slot has one reader. `NOT_KEPT` names every field of the contract's `Analysis` that none of them
uses, and why; a test compares both with the contract, so a new field needs a decision.
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from app.analysis import logic
from app.analysis.language_routing import smooth, vote
from app.db.enums import Layer
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import TurnWindow

_NO_STEP: Final = "no step asks for it yet"
_OF_THE_ENGINE: Final = "a measurement of the engine's own work"
NOT_KEPT: Final[dict[str, str]] = {
    "Analysis.quality": _NO_STEP,
    "Analysis.embeddings": _NO_STEP,
    "Analysis.sound_spans": _NO_STEP,
    "TurnVoice.id": "a joined job answers for the turns of its first request; the time finds the speaker",
    "TurnVoice.speaker": "the name we sent; the time finds the speaker",
    "TurnVoice.delivery": _NO_STEP,
    "TurnVoice.voice": _NO_STEP,
    "TurnVoice.speech_over_noise_db": "the report has the median; no layer shows one per turn",
    "SoundEvent.speaker": "only a job that finds the speakers itself names them",
    "LanguageWindow.id": "a language belongs to a time, not to a speaker",
    "NoiseReport.windows": "no table for it yet",
    "AnalysisSlotReport.message": "text for a log; the reason is kept",
    "AnalysisSlotReport.seconds": _OF_THE_ENGINE,
    "AnalysisSlotReport.transfer": _OF_THE_ENGINE,
    "AnalysisSlotReport.failed_windows": "the count is kept",
    "AnalysisModel.repository": "the model set's name and revision identify it",
    "ScoreTable.slot": "only events have a table",
}

# What the emotion model says besides emotions: a scale each, not a label to choose from.
_DIMENSIONS: Final = frozenset({"arousal", "valence", "dominance"})
# The label of a loud sound that is none of the named events.
_LOUD: Final = "loud_sound"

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
# The form of a reason the database takes (`analysis_runs.slot_reason`).
_CODE: Final = re.compile(r"[a-z][a-z0-9_-]{0,63}")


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
    """The results of one slot: annotation rows without their recording, run and speaker, what else the
    run keeps, the scores of every window, and a sentence for the job."""

    said: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    params: dict[str, Any] = field(default_factory=dict)
    scores: pb.ScoreTable | None = None


def slot_end(report: pb.AnalysisSlotReport) -> SlotEnd:
    """The one place that reads a slot's state."""
    state, reason = _STATES.get(report.state), report.reason
    if state is None:
        state, reason = "failed", MALFORMED
    elif not _CODE.fullmatch(reason):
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


def score_declaration(_table: pb.ScoreTable) -> dict[str, Any] | None:
    """What the engine says of a table's names and of its rule, in the form of `analysis.event_rule`; the
    one place that reads it. Contract 1.12 has no field for either, so nothing is declared."""
    return None


def _share(value: float) -> float:
    return min(1.0, max(0.0, value))


def _row(layer: Layer, start_s: float, end_s: float, label: str, **more: Any) -> dict[str, Any]:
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
    unscored = 0
    for turn in analysis.turns:
        unscored += turn.affect_unscored != pb.AFFECT_UNSCORED_UNSPECIFIED
        scores = {s.label: s.score for s in turn.affect}
        emotions = {label: score for label, score in scores.items() if label not in _DIMENSIONS}
        if not emotions:
            continue
        label = max(emotions, key=lambda k: emotions[k])
        rows.append(
            _row(
                Layer.emotion,
                turn.start_s,
                turn.end_s,
                label,
                confidence=_share(emotions[label]),
                attrs={"scores": scores},
            )
        )
    said = f"Classified emotion in {len(rows)} segments"
    return Found(
        said=said + (f"; {unscored} had too little clear speech to judge." if unscored else "."),
        rows=rows,
        params={"unscored": unscored},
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


_READERS: Final[Mapping[str, Callable[[pb.Analysis, Sequence[TurnWindow]], Found]]] = {
    "events": _events,
    "affect": _emotion,
    "language": _language,
    "noise": _noise,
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
    return Found(found.said, found.rows, {**counts, **how, **found.params}, found.scores)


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
