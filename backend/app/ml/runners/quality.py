"""Quality scores: Distill-MOS for speech (1 to 5) and Audiobox Aesthetics for any audio (1 to 10).

Distill-MOS 0.9.1 (PyPI wheel, `distillmos/sqa.py`): `ConvTransformerSQAModel()` loads the weights
packaged in the wheel; input `[batch, samples]` 16 kHz mono, output `[batch, 1]` MOS. A window of 10 s takes 13 ms on an
RTX A6000 and 1 to 10 s on a busy CPU.
https://github.com/microsoft/Distill-MOS

audiobox_aesthetics 0.0.4 (`infer.py`): `initialize_predictor(ckpt=None)` loads the repo by id from
the Hub cache; the repo ships no `checkpoint.pt`. `forward([{"path": tensor
[channels, samples], "sample_rate": sr}])` returns `[{"CE", "CU", "PC", "PQ"}]`; it resamples to
16 kHz, scores 10 s windows and picks the GPU itself. https://huggingface.co/facebook/audiobox-aesthetics
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import HubSnapshot, MissingModel, free_cuda
from app.ml.runtime import QualityScores

AESTHETICS_REPO = "facebook/audiobox-aesthetics"


class DistillMos:
    key = "distillmos"
    task = ModelTask.quality
    licence = "MIT"
    vram_gb = 0.4
    sample_rate = 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None
        self._device = "cpu"

    @property
    def revision(self) -> str:
        try:
            return f"distillmos-{version('distillmos')}"
        except PackageNotFoundError as exc:
            raise MissingModel("distillmos is not installed in this image") from exc

    def load(self) -> None:
        import distillmos
        import torch

        self._device = "cuda" if torch.cuda.is_available() else "cpu"
        self._model = distillmos.ConvTransformerSQAModel().to(self._device).eval()

    def unload(self) -> None:
        self._model = None
        free_cuda()

    def score(self, audio: np.ndarray, *, speech: bool) -> QualityScores:
        import torch

        if not speech:
            return QualityScores()
        x = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))[None].to(self._device)
        with torch.inference_mode():
            mos = float(self._model(x).reshape(-1)[0])
        return QualityScores(speech_mos=min(5.0, max(1.0, mos)))


class AudioboxAesthetics(HubSnapshot):
    key = AESTHETICS_REPO
    repo = AESTHETICS_REPO
    task = ModelTask.quality
    licence = "CC-BY-4.0"
    vram_gb = 1.0
    sample_rate = 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._predictor: Any = None

    def load(self) -> None:
        from audiobox_aesthetics.infer import initialize_predictor

        # The repo ships safetensors only: with no checkpoint path the package loads it by repo id
        # from HF_HUB_CACHE, offline. The snapshot check gives the usual missing-model error.
        self._snapshot()
        self._predictor = initialize_predictor(ckpt=None)

    def unload(self) -> None:
        self._predictor = None
        free_cuda()

    def score(self, audio: np.ndarray, *, speech: bool) -> QualityScores:
        import torch

        del speech  # the aesthetics axes rate any audio, speech or not
        wav = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))[None]
        (out,) = self._predictor.forward([{"path": wav, "sample_rate": self.sample_rate}])
        return QualityScores(
            pq=float(out["PQ"]), pc=float(out["PC"]), ce=float(out["CE"]), cu=float(out["CU"])
        )
