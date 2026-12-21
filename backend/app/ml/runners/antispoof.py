"""Synthetic-speech hints: DF Arena 1B, with a smaller wav2vec2 detector as the fallback.

DF Arena (Speech-Arena-2025/DF_Arena_1B_V_1 @ fb6ce85d, model card): `pipeline("antispoofing",
model=<snapshot>, trust_remote_code=True)`, one 16 kHz clip per call; it scores the first 64600 samples
(about 4 s), so we feed windows of that length. The answer has `all_scores` with "spoof" and
"bonafide"; the spoof probability is our score. Its remote code reads the config of
facebook/wav2vec2-xls-r-1b, which must also be in the store. Non-commercial licence.

The fallback (garystafford/wav2vec2-deepfake-voice-detector) is a standard audio-classification
model; the probability of its fake class is the score.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import HubSnapshot, free_cuda
from app.ml.runtime import SpoofScore

DF_ARENA = "Speech-Arena-2025/DF_Arena_1B_V_1"
WAV2VEC2 = "garystafford/wav2vec2-deepfake-voice-detector"
FAKE_WORDS = ("fake", "spoof", "synthetic", "deepfake")


def fake_probability(scores: dict[str, float]) -> float:
    """The probability of the synthetic class from a label -> probability map."""
    fake = [p for label, p in scores.items() if any(w in label.lower() for w in FAKE_WORDS)]
    if not fake:
        raise RuntimeError(f"the detector has no synthetic class among {sorted(scores)}")
    return min(1.0, max(0.0, float(max(fake))))


class DfArena(HubSnapshot):
    key = DF_ARENA
    repo = DF_ARENA
    task = ModelTask.antispoof
    licence = "non-commercial (see the model card)"
    vram_gb = 3.0
    sample_rate = 16000
    window_s = 64600 / 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._pipe: Any = None

    def load(self) -> None:
        import torch
        from transformers import pipeline

        self._pipe = pipeline(
            "antispoofing",
            model=str(self._snapshot()),
            trust_remote_code=True,
            device="cuda:0",
            dtype=torch.bfloat16,
        )

    def unload(self) -> None:
        self._pipe = None
        free_cuda()

    def score(self, audio: np.ndarray) -> SpoofScore:
        out = self._pipe(np.ascontiguousarray(audio, dtype=np.float32))
        scores = {str(k): float(v) for k, v in out["all_scores"].items()}
        return SpoofScore(score=fake_probability(scores))


class Wav2Vec2Deepfake(HubSnapshot):
    key = WAV2VEC2
    repo = WAV2VEC2
    task = ModelTask.antispoof
    licence = "Apache-2.0"
    vram_gb = 1.5
    sample_rate = 16000
    window_s = 8.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._pipe: Any = None

    def load(self) -> None:
        from transformers import pipeline

        self._pipe = pipeline(
            "audio-classification", model=str(self._snapshot()), device="cuda:0", top_k=None
        )

    def unload(self) -> None:
        self._pipe = None
        free_cuda()

    def score(self, audio: np.ndarray) -> SpoofScore:
        out = self._pipe(
            {"raw": np.ascontiguousarray(audio, dtype=np.float32), "sampling_rate": 16000}
        )
        return SpoofScore(score=fake_probability({str(r["label"]): float(r["score"]) for r in out}))
