"""The model answers 1920 samples late; cleaned audio must line up with the original, at any length."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from app.core.config import Settings
from app.ml.runners import dpdfnet


class LateEcho:
    """Stands in for the model: returns its input, delayed like DPDFNet's streaming path."""

    def __init__(self) -> None:
        self.tail = np.zeros(dpdfnet.DELAY, np.float32)

    def process(self, chunk: np.ndarray) -> np.ndarray:
        joined = np.concatenate([self.tail, chunk])
        self.tail = joined[chunk.size :]
        return joined[: chunk.size]


@pytest.mark.parametrize("seconds", [0.2, 7.0, 65.0])
def test_output_is_aligned_and_keeps_its_length(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, seconds: float
) -> None:
    rate = dpdfnet.MODEL_SR
    audio = (np.random.default_rng(3).standard_normal(int(rate * seconds)) * 0.1).astype(np.float32)
    src, dest = tmp_path / "in.flac", tmp_path / "out.flac"
    sf.write(str(src), audio, rate, subtype="PCM_24")
    runner = dpdfnet.DpdfnetEnhancer(Settings.model_construct(dpdfnet_dir=tmp_path))
    monkeypatch.setattr(runner, "load", lambda: None)
    monkeypatch.setattr(runner, "_enhancer", lambda: LateEcho())
    seen: list[Any] = []

    runner.enhance_file(src, dest, strength=1.0, progress=seen.append)

    out, out_rate = sf.read(str(dest), dtype="float32")
    assert out_rate == rate
    assert out.shape == audio.shape
    assert float(np.abs(out - audio).max()) < 1e-4
    assert seen[-1] == pytest.approx(1.0)
