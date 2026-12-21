"""Pure post-processing for quality scores, the synthetic-voice hint and search results (understanding
plan 3.4, 3.5). No I/O; unit tested."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np

from app.analysis.logic import overlap

SILENT_DBFS = -60.0
MAX_QUALITY_WINDOWS = 1440
SYNTHETIC_HINT = (
    "Possibly synthetic voice (score {score:.2f}). Detectors are often wrong on new voices, phone "
    "audio and noisy recordings, so treat this as a hint, not proof."
)


def synthetic_hint(score: float) -> str:
    return SYNTHETIC_HINT.format(score=score)


def rms_dbfs(audio: np.ndarray) -> float:
    if audio.size == 0:
        return float("-inf")
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    return 20.0 * float(np.log10(rms)) if rms > 0 else float("-inf")


# ---- quality ------------------------------------------------------------------------------------

AXES = ("pq", "pc", "ce", "cu")


@dataclass(frozen=True)
class QualityWindow:
    start_s: float
    end_s: float
    speech_s: float  # speech inside the window (what the MOS was measured on)
    speech_mos: float | None = None
    axes: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict[str, float | None]:
        return {
            "start_s": round(self.start_s, 2),
            "end_s": round(self.end_s, 2),
            "speech_mos": round(self.speech_mos, 3) if self.speech_mos is not None else None,
            **{k: round(v, 3) for k, v in self.axes.items()},
        }


@dataclass(frozen=True)
class QualityTotal:
    speech_mos: float | None
    axes: dict[str, float | None]
    speech_s: float


def speech_in(start_s: float, end_s: float, speech: Sequence[tuple[float, float]]) -> float:
    return sum(overlap(start_s, end_s, a, b) for a, b in speech)


def speech_parts(
    start_s: float, end_s: float, speech: Sequence[tuple[float, float]]
) -> list[tuple[float, float]]:
    """The speech regions clipped to a window."""
    return [(max(a, start_s), min(b, end_s)) for a, b in speech if min(b, end_s) > max(a, start_s)]


def total_quality(windows: Sequence[QualityWindow]) -> QualityTotal:
    """MOS weighted by speech seconds per window; aesthetics weighted by window length."""
    mos_pairs = [(w.speech_mos, w.speech_s) for w in windows if w.speech_mos is not None]
    mos_weight = sum(s for _, s in mos_pairs)
    mos = sum(m * s for m, s in mos_pairs) / mos_weight if mos_weight > 0 else None
    axes: dict[str, float | None] = {}
    for axis in AXES:
        pairs = [(w.axes[axis], w.end_s - w.start_s) for w in windows if axis in w.axes]
        weight = sum(d for _, d in pairs)
        axes[axis] = sum(v * d for v, d in pairs) / weight if weight > 0 else None
    return QualityTotal(
        speech_mos=None if mos is None else min(5.0, max(1.0, mos)),
        axes=axes,
        speech_s=sum(w.speech_s for w in windows),
    )


def bounded(
    windows: Sequence[QualityWindow], limit: int = MAX_QUALITY_WINDOWS
) -> list[dict[str, float | None]]:
    """At most `limit` windows for storage: neighbours are averaged when there are more."""
    if len(windows) <= limit:
        return [w.as_dict() for w in windows]
    group = -(-len(windows) // limit)
    out = []
    for i in range(0, len(windows), group):
        part = windows[i : i + group]
        total = total_quality(part)
        out.append(
            QualityWindow(
                part[0].start_s,
                part[-1].end_s,
                total.speech_s,
                total.speech_mos,
                {k: v for k, v in total.axes.items() if v is not None},
            ).as_dict()
        )
    return out


# ---- synthetic voice ----------------------------------------------------------------------------


def speaker_scores(scored: Iterable[tuple[int | None, float, float]]) -> dict[int, float]:
    """Duration-weighted mean score per speaker from (speaker id, seconds, score)."""
    sums: dict[int, float] = defaultdict(float)
    weights: dict[int, float] = defaultdict(float)
    for speaker, seconds, score in scored:
        if speaker is None or seconds <= 0:
            continue
        sums[speaker] += score * seconds
        weights[speaker] += seconds
    return {k: min(1.0, max(0.0, sums[k] / weights[k])) for k in sums}


# ---- search -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Hit:
    recording_id: int
    start_s: float
    end_s: float
    score: float


@dataclass(frozen=True)
class Group:
    recording_id: int
    score: float
    ranges: list[tuple[float, float, float]]  # (start, end, score)


def group_hits(hits: Iterable[Hit], limit: int) -> list[Group]:
    """Hits by recording, best recording first; touching or overlapping windows join into one
    range that keeps the best score."""
    by_rec: dict[int, list[Hit]] = defaultdict(list)
    for h in hits:
        by_rec[h.recording_id].append(h)
    groups: list[Group] = []
    for rec_id, items in by_rec.items():
        ranges: list[list[float]] = []
        for h in sorted(items, key=lambda x: x.start_s):
            if ranges and h.start_s <= ranges[-1][1] + 1e-6:
                ranges[-1][1] = max(ranges[-1][1], h.end_s)
                ranges[-1][2] = max(ranges[-1][2], h.score)
            else:
                ranges.append([h.start_s, h.end_s, h.score])
        ranked = sorted(ranges, key=lambda r: -r[2])
        groups.append(
            Group(
                rec_id,
                max(r[2] for r in ranges),
                [(round(a, 2), round(b, 2), round(s, 4)) for a, b, s in ranked],
            )
        )
    groups.sort(key=lambda g: -g.score)
    return groups[:limit]
