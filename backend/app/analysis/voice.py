"""Voice measurements: pitch, formants, HNR, jitter and shimmer.

A speaker's come from the audio engine, turn by turn (`engine.analysis_result`); those of a range picked in
the editor are made here, with Praat through Parselmouth. `summarize` joins either kind.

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
    """Values at equal steps from the start of the audio, None where there is no voice; or the one median of
    a turn. `Measurement.value_s` says what a value stands for."""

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
    measured_s: float
    # The audio engine's alone.
    pitch_spread_st: float | None
    loudness_db: float | None

    def as_dict(self) -> dict[str, float | None]:
        return asdict(self)


@dataclass(frozen=True)
class Measurement:
    """One stretch of speech. None is unknown, never zero. `measured_s` is how much of it the measures cover
    and `voiced_s` the part of that with a voice, which can be less than the stretch is long."""

    track: VoiceTrack
    value_s: float  # the voiced time one value of the track stands for
    voiced_s: float
    measured_s: float
    pitch_min_hz: float | None = None
    pitch_max_hz: float | None = None
    hnr_db: float | None = None
    jitter: float | None = None  # a fraction (0.01 is 1 %)
    shimmer: float | None = None
    pitch_spread_st: float | None = None
    # Of the whole stretch, `length_s` long, whatever the others cover.
    length_s: float = 0.0
    loudness_db: float | None = None


def _finite(value: float) -> float | None:
    return round(float(value), 2) if np.isfinite(value) else None


def measure(audio: np.ndarray, sample_rate: int) -> Measurement:
    """Measure mono float audio; audio too short or silent gives empty values, not an error."""
    import parselmouth
    from parselmouth.praat import call

    frames = round(audio.size / sample_rate / STEP_S)
    none: list[float | None] = [None] * frames
    empty = Measurement(VoiceTrack(none, none, none, none), STEP_S, 0.0, frames * STEP_S)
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
    heard = [f for f in pitch_track if f is not None]
    return Measurement(
        VoiceTrack(pitch_track, *formants),
        value_s=STEP_S,
        voiced_s=len(heard) * STEP_S,
        measured_s=frames * STEP_S,
        pitch_min_hz=min(heard, default=None),
        pitch_max_hz=max(heard, default=None),
        hnr_db=hnr,
        jitter=jitter if jitter is not None and np.isfinite(jitter) else None,
        shimmer=shimmer if shimmer is not None and np.isfinite(shimmer) else None,
    )


type Weighed = Sequence[tuple[float | None, float]]  # values, and the seconds each stands for


def _known(pairs: Weighed) -> tuple[np.ndarray, np.ndarray]:
    kept = [(v, w) for v, w in pairs if v is not None and w > 0]
    values, weights = np.asarray(kept, dtype=np.float64).reshape(-1, 2).T
    return values, weights


def _mean(pairs: Weighed, scale: float = 1.0) -> float | None:
    values, weights = _known(pairs)
    return round(float(np.average(values, weights=weights)) * scale, 3) if values.size else None


def _median(pairs: Weighed) -> float | None:
    """The value with half of the time on either side; between two values, the middle of them, as the plain
    median has it."""
    values, weights = _known(pairs)
    if not values.size:
        return None
    # Divided by the largest, equal weights are 1 and add up without an error.
    weights = weights / weights.max()
    low = np.quantile(values, 0.5, weights=weights, method="inverted_cdf")
    high = -np.quantile(-values, 0.5, weights=weights, method="inverted_cdf")
    return _finite(float(low + high) / 2)


def summarize(parts: Sequence[Measurement]) -> VoiceSummary:
    """One summary over measured stretches (one selection, or a speaker's turns). The figures of the
    voice count by the voiced time they were measured on: a turn of three minutes whose first minute was read
    counts one minute. Pitch and formants are medians over that time, of all values where a stretch has a
    track and of the turns' own medians where it has not; HNR, jitter and shimmer are means. Loudness is
    the median by the length of the turns."""

    def track(name: str) -> float | None:
        return _median([(v, p.value_s) for p in parts for v in getattr(p.track, name)])

    def voiced(name: str) -> list[tuple[float | None, float]]:
        return [(getattr(p, name), p.voiced_s) for p in parts]

    measured = sum(p.measured_s for p in parts)
    lowest = [p.pitch_min_hz for p in parts if p.pitch_min_hz is not None]
    highest = [p.pitch_max_hz for p in parts if p.pitch_max_hz is not None]
    return VoiceSummary(
        f0_median_hz=track("pitch_hz"),
        f0_min_hz=_finite(min(lowest)) if lowest else None,
        f0_max_hz=_finite(max(highest)) if highest else None,
        f1_hz=track("f1_hz"),
        f2_hz=track("f2_hz"),
        f3_hz=track("f3_hz"),
        hnr_db=_mean(voiced("hnr_db")),
        jitter_pct=_mean(voiced("jitter"), 100.0),
        shimmer_pct=_mean(voiced("shimmer"), 100.0),
        voiced_fraction=round(sum(p.voiced_s for p in parts) / measured, 3) if measured else 0.0,
        measured_s=round(measured, 2),
        pitch_spread_st=_median(voiced("pitch_spread_st")),
        loudness_db=_median([(p.loudness_db, p.length_s) for p in parts]),
    )
