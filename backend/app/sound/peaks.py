"""Waveform peaks computed once at ingest and served as JSON (wavesurfer `peaks` + `duration`)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import soundfile as sf

from app.sound.audio import BLOCK_FRAMES

# Detail for zoom on short files, bounded size for long ones (about 180k values for 4 h).
MAX_PEAKS = 180_000
MAX_PEAKS_PER_SECOND = 100


def peaks_per_second(duration_s: float) -> float:
    if duration_s <= 0:
        return float(MAX_PEAKS_PER_SECOND)
    return float(min(MAX_PEAKS_PER_SECOND, max(1.0, MAX_PEAKS / duration_s)))


def compute_peaks(path: Path) -> dict[str, object]:
    """Max absolute value per bucket over all channels, rounded to 3 decimals."""
    with sf.SoundFile(str(path)) as snd:
        sr = int(snd.samplerate)
        duration = snd.frames / sr if sr else 0.0
        pps = peaks_per_second(duration)
        bucket = max(1, round(sr / pps))
        values: list[float] = []
        carry = np.zeros(0, dtype=np.float32)
        for block in snd.blocks(blocksize=BLOCK_FRAMES, dtype="float32", always_2d=True):
            mono = np.concatenate([carry, np.abs(block).max(axis=1)])
            whole = (mono.size // bucket) * bucket
            if whole:
                values.extend(mono[:whole].reshape(-1, bucket).max(axis=1).tolist())
            carry = mono[whole:]
        if carry.size:
            values.append(float(carry.max()))
    return {
        "duration_s": duration,
        "peaks_per_second": sr / bucket if sr else pps,
        "peaks": [[round(v, 3) for v in values]],
    }


def write_peaks(path: Path, dest: Path) -> None:
    dest.write_text(json.dumps(compute_peaks(path), separators=(",", ":")), encoding="utf-8")
