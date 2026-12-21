"""Voice measurements with Praat through Parselmouth: pitch, formants, HNR, jitter and shimmer.

Praat's standard settings (Parselmouth 0.4.7, https://parselmouth.readthedocs.io/): pitch by
autocorrelation from 75 to 600 Hz, Burg formants up to 5500 Hz, harmonicity by cross-correlation, and
local jitter and shimmer from the periodic point process with Praat's default arguments.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np

STEP_S = 0.01
PITCH_FLOOR_HZ = 75.0
PITCH_CEILING_HZ = 600.0
MAX_FORMANT_HZ = 5500.0
UNDEFINED_HNR = -200.0  # Praat's value for frames without periodicity


@dataclass(frozen=True)
class VoiceTrack:
    """Values every STEP_S from the start of the audio; None where there is no voice."""

    pitch_hz: list[float | None]
    f1_hz: list[float | None]
    f2_hz: list[float | None]
    f3_hz: list[float | None]


@dataclass(frozen=True)
class VoiceSummary:
    f0_median_hz: float | None
    f0_min_hz: float | None
    f0_max_hz: float | None
    f1_hz: float | None
    f2_hz: float | None
    f3_hz: float | None
    hnr_db: float | None
    jitter_pct: float | None
    shimmer_pct: float | None
    voiced_fraction: float

    def as_dict(self) -> dict[str, float | None]:
        return asdict(self)


@dataclass(frozen=True)
class Measurement:
    track: VoiceTrack
    hnr_db: float | None
    jitter: float | None  # a fraction (0.01 is 1 %)
    shimmer: float | None


def _finite(value: float) -> float | None:
    return round(float(value), 2) if np.isfinite(value) else None


def measure(audio: np.ndarray, sample_rate: int) -> Measurement:
    """Measure mono float audio; audio too short or silent gives empty values, not an error."""
    import parselmouth
    from parselmouth.praat import call

    frames = round(audio.size / sample_rate / STEP_S)
    none: list[float | None] = [None] * frames
    empty = Measurement(VoiceTrack(none, none, none, none), None, None, None)
    if audio.size < int(0.1 * sample_rate) or not np.any(audio):
        return empty
    snd = parselmouth.Sound(np.asarray(audio, dtype=np.float64), sampling_frequency=sample_rate)
    pitch = snd.to_pitch(
        time_step=STEP_S, pitch_floor=PITCH_FLOOR_HZ, pitch_ceiling=PITCH_CEILING_HZ
    )
    f0 = np.asarray(pitch.selected_array["frequency"], dtype=np.float64)
    xs = np.asarray(pitch.xs(), dtype=np.float64)
    if xs.size == 0:
        return empty
    grid = (np.arange(frames) + 0.5) * STEP_S
    nearest = np.clip(np.searchsorted(xs, grid), 0, xs.size - 1)
    voiced = (f0[nearest] > 0) & (np.abs(xs[nearest] - grid) <= STEP_S)
    formant = snd.to_formant_burg(
        time_step=STEP_S, max_number_of_formants=5.0, maximum_formant=MAX_FORMANT_HZ
    )
    pitch_track: list[float | None] = []
    formants: list[list[float | None]] = [[], [], []]
    for t, idx, ok in zip(grid, nearest, voiced, strict=True):
        pitch_track.append(_finite(f0[idx]) if ok else None)
        for n in range(3):
            formants[n].append(_finite(formant.get_value_at_time(n + 1, float(t))) if ok else None)
    hnr_values = np.asarray(snd.to_harmonicity_cc(time_step=STEP_S).values).ravel()
    hnr_values = hnr_values[hnr_values != UNDEFINED_HNR]
    hnr = float(hnr_values.mean()) if hnr_values.size else None
    jitter = shimmer = None
    if voiced.any():
        points = call(snd, "To PointProcess (periodic, cc)", PITCH_FLOOR_HZ, PITCH_CEILING_HZ)
        jitter = float(call(points, "Get jitter (local)", 0.0, 0.0, 0.0001, 0.02, 1.3))
        shimmer = float(
            call([snd, points], "Get shimmer (local)", 0.0, 0.0, 0.0001, 0.02, 1.3, 1.6)
        )
    return Measurement(
        VoiceTrack(pitch_track, *formants),
        hnr,
        jitter if jitter is not None and np.isfinite(jitter) else None,
        shimmer if shimmer is not None and np.isfinite(shimmer) else None,
    )


def _defined(values: Sequence[float | None]) -> np.ndarray:
    return np.asarray([v for v in values if v is not None], dtype=np.float64)


def _weighted(pairs: Sequence[tuple[float | None, int]]) -> float | None:
    kept = [(v, w) for v, w in pairs if v is not None and w > 0]
    total = sum(w for _, w in kept)
    return sum(v * w for v, w in kept) / total if total else None


def summarize(parts: Sequence[Measurement]) -> VoiceSummary:
    """One summary over measured stretches (one selection, or a speaker's turns): pitch and
    formant values are pooled; HNR, jitter and shimmer are averaged by voiced frames."""
    pitch = np.concatenate([_defined(p.track.pitch_hz) for p in parts]) if parts else np.zeros(0)
    total = sum(len(p.track.pitch_hz) for p in parts)
    weights = [sum(v is not None for v in p.track.pitch_hz) for p in parts]

    def median(attr: str) -> float | None:
        if not parts:
            return None
        vals = np.concatenate([_defined(getattr(p.track, attr)) for p in parts])
        return _finite(float(np.median(vals))) if vals.size else None

    def mean(attr: str, scale: float = 1.0) -> float | None:
        value = _weighted([(getattr(p, attr), w) for p, w in zip(parts, weights, strict=True)])
        return round(value * scale, 3) if value is not None else None

    return VoiceSummary(
        f0_median_hz=_finite(float(np.median(pitch))) if pitch.size else None,
        f0_min_hz=_finite(float(pitch.min())) if pitch.size else None,
        f0_max_hz=_finite(float(pitch.max())) if pitch.size else None,
        f1_hz=median("f1_hz"),
        f2_hz=median("f2_hz"),
        f3_hz=median("f3_hz"),
        hnr_db=mean("hnr_db"),
        jitter_pct=mean("jitter", 100.0),
        shimmer_pct=mean("shimmer", 100.0),
        voiced_fraction=round(pitch.size / total, 3) if total else 0.0,
    )
