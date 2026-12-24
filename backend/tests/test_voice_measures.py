"""Voice measurements on synthetic signals (understanding plan A4): a harmonic tone of known pitch
and a source-filter vowel of known formants."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.signal import lfilter

from app.analysis.voice import STEP_S, measure, summarize

SR = 16000


def harmonic_tone(f0: float, seconds: float = 2.0) -> np.ndarray:
    t = np.arange(int(SR * seconds)) / SR
    tone = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, 8))
    return (0.3 * tone / np.max(np.abs(tone))).astype(np.float32)


def vowel(f0: float, formants: list[tuple[float, float]], seconds: float = 1.5) -> np.ndarray:
    """Glottal pulses through two-pole resonators (one per formant, centre and bandwidth)."""
    source = np.zeros(int(SR * seconds))
    source[:: int(SR / f0)] = 1.0
    out = source
    for freq, bw in formants:
        r = np.exp(-np.pi * bw / SR)
        theta = 2 * np.pi * freq / SR
        out = lfilter([1 - r], [1, -2 * r * np.cos(theta), r * r], out)
    return (0.3 * out / np.max(np.abs(out))).astype(np.float32)


def test_pitch_of_a_150_hz_harmonic_tone() -> None:
    m = measure(harmonic_tone(150.0), SR)
    summary = summarize([m])
    assert summary.f0_median_hz == pytest.approx(150.0, abs=2.0)
    assert summary.voiced_fraction > 0.8
    assert len(m.track.pitch_hz) == round(2.0 / STEP_S)


def test_formants_of_a_synthetic_vowel() -> None:
    audio = vowel(120.0, [(700.0, 80.0), (1200.0, 90.0), (2600.0, 120.0), (3500.0, 150.0)])
    summary = summarize([measure(audio, SR)])
    assert summary.f1_hz == pytest.approx(700.0, rel=0.10)
    assert summary.f2_hz == pytest.approx(1200.0, rel=0.10)
    assert summary.f0_median_hz == pytest.approx(120.0, abs=3.0)
    assert summary.hnr_db is not None and summary.hnr_db > 10
    assert summary.jitter_pct is not None and summary.jitter_pct < 1.0


def test_silence_and_slivers_give_empty_values() -> None:
    for audio in (np.zeros(SR, np.float32), np.ones(10, np.float32)):
        summary = summarize([measure(audio, SR)])
        assert summary.f0_median_hz is None and summary.voiced_fraction == 0.0


def test_summary_pools_several_stretches() -> None:
    parts = [measure(harmonic_tone(120.0, 1.0), SR), measure(harmonic_tone(240.0, 1.0), SR)]
    summary = summarize(parts)
    # Of 100 values at 120 and 100 at 240: the middle, as the median of a list has it.
    assert summary.f0_median_hz == pytest.approx(180.0, abs=3.0)
    assert summary.f0_min_hz == pytest.approx(120.0, abs=3.0)
    assert summary.f0_max_hz == pytest.approx(240.0, abs=3.0)
