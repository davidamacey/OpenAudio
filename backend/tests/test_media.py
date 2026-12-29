"""ffmpeg probe and transcode for every accepted container, peaks, loudness and audio edits.

Uses ffmpeg from PATH (in every image) on audio generated in the test; no committed audio.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import cast

import numpy as np
import pytest
import soundfile as sf

from app.sound import audio, ffmpeg
from app.sound.peaks import compute_peaks, peaks_per_second

FFMPEG = shutil.which("ffmpeg")

DURATION = 3.0


def _make(path: Path, *args: str) -> Path:
    assert FFMPEG is not None, "ffmpeg must be on PATH (it is in every image)"
    subprocess.run(
        [FFMPEG, "-nostdin", "-v", "error", "-y", *args, str(path)], check=True, capture_output=True
    )
    return path


def _tone(tmp: Path, name: str, *codec: str, video: bool = False) -> Path:
    inputs = ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={DURATION}"]
    if video:
        inputs += ["-f", "lavfi", "-i", f"testsrc=size=64x64:rate=10:duration={DURATION}"]
    return _make(tmp / name, *inputs, *codec, "-shortest")


CASES = {
    "wav": (),
    "flac": (),
    "mp3": ("-c:a", "libmp3lame"),
    "ogg": ("-c:a", "libvorbis"),
    "m4a": ("-c:a", "aac"),
    "aac": ("-c:a", "aac", "-f", "adts"),
    "webm": ("-c:a", "libopus"),
    "opus": ("-c:a", "libopus"),
    "aiff": (),
    "au": (),
    "caf": ("-c:a", "pcm_s16le"),
    "w64": (),
    "wv": ("-c:a", "wavpack"),
    "ac3": ("-c:a", "ac3"),
    "eac3": ("-c:a", "eac3"),
    "wma": ("-c:a", "wmav2"),
}
VIDEO_CASES = {
    "mp4": ("-c:v", "libx264", "-c:a", "aac"),
    "mkv": ("-c:v", "libx264", "-c:a", "aac"),
    "webm": ("-c:v", "libvpx-vp9", "-c:a", "libopus"),
    "mov": ("-c:v", "libx264", "-c:a", "aac"),
    "flv": ("-c:v", "flv", "-c:a", "aac"),
    "mpg": ("-c:v", "mpeg2video", "-c:a", "mp2"),
}


@pytest.mark.parametrize("ext", sorted(CASES))
def test_audio_containers_transcode_to_canonical_flac(tmp_path: Path, ext: str) -> None:
    src = _tone(tmp_path, f"in.{ext}", *CASES[ext])
    meta = ffmpeg.probe(src)
    out = tmp_path / "canonical.flac"
    ffmpeg.to_flac(src, out, limit_s=60)
    sr, channels, frames = audio.info(out)
    assert channels == 1
    assert abs(frames / sr - DURATION) < 0.1
    assert meta.duration_s is None or abs(meta.duration_s - frames / sr) < 0.1


@pytest.mark.parametrize("ext", sorted(VIDEO_CASES))
def test_video_files_give_their_audio_track(tmp_path: Path, ext: str) -> None:
    src = _tone(tmp_path, f"in.{ext}", *VIDEO_CASES[ext], video=True)
    out = tmp_path / "canonical.flac"
    ffmpeg.to_flac(src, out, limit_s=60)
    _, _, frames = audio.info(out)
    assert frames > 0


def test_probe_refuses_a_file_without_audio(tmp_path: Path) -> None:
    src = _make(
        tmp_path / "silent.mp4",
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=32x32:duration=1",
        "-c:v",
        "libx264",
    )
    with pytest.raises(ffmpeg.MediaError, match="no audio stream"):
        ffmpeg.probe(src)


def test_probe_refuses_garbage(tmp_path: Path) -> None:
    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"not audio at all" * 100)
    with pytest.raises(ffmpeg.MediaError, match="not a readable media file"):
        ffmpeg.probe(junk)


def test_a_file_with_an_empty_audio_stream_has_no_frames(tmp_path: Path) -> None:
    """A FLAC header has 0 for "length unknown", which libsndfile gives as its largest number."""
    src, dest = tmp_path / "empty.wav", tmp_path / "canonical.flac"
    sf.write(src, np.zeros(0, np.float32), 16000)
    ffmpeg.to_flac(src, dest, limit_s=60)
    assert sf.info(dest).frames > 2**60
    assert audio.info(dest) == (16000, 1, 0)


def test_peaks_cover_the_duration_and_stay_in_range(tmp_path: Path) -> None:
    sr = 16000
    sig = np.concatenate([np.zeros(sr), 0.5 * np.ones(sr)]).astype(np.float32)
    path = tmp_path / "steps.flac"
    sf.write(path, sig, sr)
    peaks = compute_peaks(path)
    values = cast(list[list[float]], peaks["peaks"])[0]
    rate = cast(float, peaks["peaks_per_second"])
    assert len(values) == pytest.approx(2.0 * rate, abs=1)
    assert max(values) == pytest.approx(0.5, abs=0.01)
    assert values[0] == 0.0
    json.dumps(peaks)


def test_peaks_per_second_bounds_long_files() -> None:
    assert peaks_per_second(10) == 100
    assert peaks_per_second(4 * 3600) * 4 * 3600 <= 180_000 + 1


def test_loudness_reads_the_ebur128_summary(tmp_path: Path) -> None:
    src = _tone(tmp_path, "tone.flac")
    loud = ffmpeg.loudness(src)
    assert loud.integrated_lufs is not None and -30 < loud.integrated_lufs < 0
    assert loud.true_peak_dbtp is not None and loud.true_peak_dbtp <= 0.5


def test_read_mono_resamples_a_window(tmp_path: Path) -> None:
    sr = 48000
    t = np.arange(sr * 2) / sr
    path = tmp_path / "s.flac"
    sf.write(path, np.stack([np.sin(2 * np.pi * 100 * t)] * 2, axis=1).astype(np.float32), sr)
    out = audio.read_mono(path, 16000, 0.5, 1.5)
    assert out.size == pytest.approx(16000, abs=32)
    assert out.dtype == np.float32


def test_concat_keeps_only_the_regions(tmp_path: Path) -> None:
    sr = 8000
    path = tmp_path / "s.flac"
    sf.write(path, np.ones(sr * 4, np.float32) * 0.5, sr)
    out = tmp_path / "o.flac"
    duration = audio.concat_regions(path, out, [(0.0, 1.0), (2.0, 2.5), (2.4, 3.0)])
    assert duration == pytest.approx(2.0, abs=0.01)


def test_mute_zeroes_the_range_and_bleep_replaces_it(tmp_path: Path) -> None:
    sr = 8000
    path = tmp_path / "s.flac"
    sf.write(path, np.ones(sr * 3, np.float32) * 0.5, sr)
    muted, bleeped = tmp_path / "m.flac", tmp_path / "b.flac"
    assert audio.blank_ranges(path, muted, [(1.0, 2.0)], "mute") == 1
    audio.blank_ranges(path, bleeped, [(1.0, 2.0)], "bleep")
    m, _ = sf.read(muted)
    b, _ = sf.read(bleeped)
    middle = slice(int(1.1 * sr), int(1.9 * sr))
    assert np.abs(m[middle]).max() < 1e-3
    assert np.abs(m[: int(0.9 * sr)] - 0.5).max() < 1e-3
    assert 0.05 < np.abs(b[middle]).max() < 0.15  # -20 dBFS tone, no speech left
    assert np.abs(np.diff(b[middle])).max() > 0.01


def test_gain_scales_and_clips(tmp_path: Path) -> None:
    sr = 8000
    path = tmp_path / "s.flac"
    sf.write(path, np.ones(sr, np.float32) * 0.25, sr)
    out = tmp_path / "g.flac"
    audio.apply_gain(path, out, 6.0206)
    data, _ = sf.read(out)
    assert data.max() == pytest.approx(0.5, abs=1e-3)
