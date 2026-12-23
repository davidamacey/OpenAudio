"""Every downloaded sample still probes and decodes under app.sound.ffmpeg's input limits, with the
image's own ffmpeg. Needs only the samples, not the running stack."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.sound import audio, ffmpeg
from tests.samples import SAMPLES

pytestmark = pytest.mark.e2e


def test_every_sample_probes_and_decodes(tmp_path: Path) -> None:
    files = sorted(SAMPLES.rglob("*.wav"))
    assert files, f"no samples under {SAMPLES}: run scripts/download-samples.py"
    for number, source in enumerate(files):
        meta = ffmpeg.probe(source)
        flac = tmp_path / f"{number}.flac"
        ffmpeg.to_flac(source, flac, limit_s=4 * 3600)
        sr, _channels, frames = audio.info(flac)
        assert meta.duration_s == pytest.approx(frames / sr, abs=0.1), source
