"""Read and write audio in bounded blocks: soundfile for I/O, soxr for resampling (BE H10).

Nothing here loads a whole file at its native rate. Model inputs are mono float32 at the model's
rate (16 kHz mono float32 of a 4 h recording is about 0.9 GB, the bound MAX_AUDIO_SECONDS sets).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

BLOCK_FRAMES = 1 << 18  # ~5.5 s at 48 kHz per read
FADE_S = 0.005  # click-free edges where audio is cut, joined, muted or bleeped


# More samples than the 36 bits of a FLAC header can state: https://www.rfc-editor.org/rfc/rfc9639#section-8.2
_UNKNOWN_FRAMES = 2**36


def info(path: Path) -> tuple[int, int, int]:
    """(sample_rate, channels, frames) of a file soundfile can read and that states its length, as every file the app
    writes does."""
    meta = sf.info(str(path))
    frames = int(meta.frames)
    # 0 in a FLAC header may mean "unknown", so libsndfile gives its largest number for a file with no audio.
    return int(meta.samplerate), int(meta.channels), 0 if frames >= _UNKNOWN_FRAMES else frames


def iter_mono(
    path: Path,
    target_sr: int | None = None,
    start_s: float = 0.0,
    end_s: float | None = None,
) -> Iterator[np.ndarray]:
    """Mono float32 blocks of [start_s, end_s), resampled to target_sr when given."""
    with sf.SoundFile(str(path)) as snd:
        sr = int(snd.samplerate)
        start = max(0, round(start_s * sr))
        stop = snd.frames if end_s is None else min(snd.frames, round(end_s * sr))
        snd.seek(min(start, snd.frames))
        remaining = max(0, stop - start)
        stream = (
            soxr.ResampleStream(sr, target_sr, 1, dtype="float32")
            if target_sr and target_sr != sr
            else None
        )
        while remaining > 0:
            block = snd.read(min(BLOCK_FRAMES, remaining), dtype="float32", always_2d=True)
            if block.shape[0] == 0:
                break
            remaining -= block.shape[0]
            mono = block.mean(axis=1, dtype=np.float32)
            if stream is not None:
                mono = stream.resample_chunk(mono, last=remaining <= 0)
            if mono.size:
                yield mono
        if stream is not None and remaining > 0:
            tail = stream.resample_chunk(np.zeros(0, np.float32), last=True)
            if tail.size:
                yield tail


def read_mono(
    path: Path, target_sr: int, start_s: float = 0.0, end_s: float | None = None
) -> np.ndarray:
    blocks = list(iter_mono(path, target_sr, start_s, end_s))
    return np.concatenate(blocks) if blocks else np.zeros(0, np.float32)


def read_frames(path: Path, start_s: float, end_s: float) -> tuple[np.ndarray, int]:
    """A bounded region at the native rate and channel count, as (frames, channels) float32."""
    with sf.SoundFile(str(path)) as snd:
        sr = int(snd.samplerate)
        start = max(0, round(start_s * sr))
        stop = min(snd.frames, round(end_s * sr))
        snd.seek(min(start, snd.frames))
        return snd.read(max(0, stop - start), dtype="float32", always_2d=True), sr


def resample(frames: np.ndarray, sr: int, target_sr: int) -> np.ndarray:
    if sr == target_sr:
        return frames
    out: np.ndarray = soxr.resample(frames, sr, target_sr)
    return out.astype(np.float32, copy=False)


def write_flac(path: Path, frames: np.ndarray, sr: int) -> None:
    sf.write(str(path), frames, sr, format="FLAC", subtype="PCM_24")


def _fade(n: int) -> np.ndarray:
    return np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]


def _merge(ranges: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    merged: list[tuple[float, float]] = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def concat_regions(src: Path, dest: Path, keep: Sequence[tuple[float, float]]) -> float:
    """Write the kept regions of src one after another (short fades at each joint).

    Returns the output duration in seconds.
    """
    sr, channels, _ = info(src)
    fade = max(1, int(FADE_S * sr))
    total = 0
    with sf.SoundFile(str(dest), "w", sr, channels, subtype="PCM_24", format="FLAC") as out:
        for start, end in _merge(keep):
            frames, _ = read_frames(src, start, end)
            if frames.shape[0] == 0:
                continue
            n = min(fade, frames.shape[0] // 2)
            if n:
                ramp = _fade(n)
                frames[:n] *= ramp
                frames[-n:] *= ramp[::-1]
            out.write(frames)
            total += frames.shape[0]
    return total / sr


def blank_ranges(src: Path, dest: Path, ranges: Sequence[tuple[float, float]], mode: str) -> int:
    """Copy src to dest with each range muted or replaced by a 1 kHz tone at -20 dBFS.

    Returns how many ranges were applied. Edges get 5 ms fades so no click gives a word away.
    """
    sr, channels, frames_total = info(src)
    fade = max(1, int(FADE_S * sr))
    spans = [
        (max(0, int(s * sr)), min(frames_total, int(np.ceil(e * sr)))) for s, e in _merge(ranges)
    ]
    spans = [(a, b) for a, b in spans if b > a]
    tone_amp = np.float32(10 ** (-20 / 20))
    with (
        sf.SoundFile(str(src)) as snd,
        sf.SoundFile(str(dest), "w", sr, channels, subtype="PCM_24", format="FLAC") as out,
    ):
        pos = 0
        while pos < frames_total:
            block = snd.read(min(BLOCK_FRAMES, frames_total - pos), dtype="float32", always_2d=True)
            if block.shape[0] == 0:
                break
            idx = np.arange(pos, pos + block.shape[0])
            for a, b in spans:
                if b <= pos or a >= pos + block.shape[0]:
                    continue
                mask = (idx >= a) & (idx < b)
                # Gain is 0 inside the range with linear ramps of `fade` frames at both edges.
                gain = np.clip(np.minimum(idx - a, b - 1 - idx) / fade, 0.0, 1.0).astype(np.float32)
                keep = 1.0 - np.where(mask, gain, 0.0).astype(np.float32)
                block *= keep[:, None]
                if mode == "bleep":
                    tone = tone_amp * np.sin(2 * np.pi * 1000.0 * idx / sr).astype(np.float32)
                    block += (np.where(mask, gain, 0.0) * tone)[:, None]
            out.write(block)
            pos += block.shape[0]
    return len(spans)


def apply_gain(src: Path, dest: Path, gain_db: float) -> None:
    """Copy src to dest scaled by gain_db (loudness normalisation), clipped to full scale."""
    sr, channels, _ = info(src)
    factor = np.float32(10 ** (gain_db / 20))
    with (
        sf.SoundFile(str(src)) as snd,
        sf.SoundFile(str(dest), "w", sr, channels, subtype="PCM_24", format="FLAC") as out,
    ):
        for block in snd.blocks(blocksize=BLOCK_FRAMES, dtype="float32", always_2d=True):
            out.write(np.clip(block * factor, -1.0, 1.0))
