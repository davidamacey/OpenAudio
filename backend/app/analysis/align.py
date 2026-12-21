"""Multitrack alignment: the time offset of each recording against a reference.

`correlation` cross-correlates the waveforms; `transient` cross-correlates onset envelopes (claps,
door slams; robust to different microphones and gain), which was misnamed "clap" before (BE
"Alignment"); `timestamp` uses each file's creation time. FFT correlation via scipy.signal.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
from scipy import signal

ALIGN_SR = 8000


def _envelope(x: np.ndarray) -> np.ndarray:
    diff = np.abs(np.diff(x, prepend=x[:1]))
    win = max(1, ALIGN_SR // 1000)
    return np.convolve(diff, np.ones(win, dtype=np.float32) / win, mode="same")


def lag_seconds(reference: np.ndarray, other: np.ndarray, method: str) -> tuple[float, float]:
    """Where `other` starts on the reference's timeline (seconds, positive = later) and a 0..1
    confidence (peak height against the correlation's spread)."""
    if method == "transient":
        reference, other = _envelope(reference), _envelope(other)
    a = (reference - reference.mean()) / (reference.std() + 1e-9)
    b = (other - other.mean()) / (other.std() + 1e-9)
    corr = signal.correlate(a, b, mode="full", method="fft")
    lags = signal.correlation_lags(a.size, b.size, mode="full")
    peak = int(np.argmax(corr))
    spread = float(np.median(np.abs(corr))) + 1e-9
    confidence = float(1.0 - np.exp(-(corr[peak] / spread) / 20.0))
    return float(lags[peak]) / ALIGN_SR, confidence


def timestamp_offset(reference: str | None, other: str | None) -> float | None:
    """Offset from ISO creation times (container metadata), or None when either is missing."""
    if not reference or not other:
        return None
    a = datetime.fromisoformat(reference.replace("Z", "+00:00"))
    b = datetime.fromisoformat(other.replace("Z", "+00:00"))
    return (b - a).total_seconds()
