"""Spoken language identification with SpeechBrain's VoxLingua107 ECAPA model (107 languages).

Per speechbrain 1.1.2 (`inference/classifiers.py`) and the model card: `EncoderClassifier.
from_hparams(source, savedir, overrides={"pretrained_path": source}, run_opts={"device": ...})`;
the override keeps it offline (hyperparams.yaml points `pretrained_path` at the Hub id) and the
savedir, which gets links to the local files, lives under SCRATCH_DIR. `classify_batch` takes 16 kHz
float audio `[batch, time]` and returns log-probabilities over 107 labels like "th: Thai".
https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa

Needs only numpy, torch and speechbrain, so OpenTranscribe can copy it with `language_routing.py`.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import HubSnapshot, cuda_device, free_cuda
from app.ml.runtime import LanguageGuess

REPO = "speechbrain/lang-id-voxlingua107-ecapa"


def iso_code(label: str) -> str:
    """ "th: Thai" -> "th"."""
    return label.split(":", 1)[0].strip().lower()


class SpeechBrainLanguage(HubSnapshot):
    key = REPO
    repo = REPO
    task = ModelTask.language
    licence = "Apache-2.0"
    vram_gb = 0.5
    sample_rate = 16000
    min_seconds = 1.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._clf: Any = None
        self._codes: list[str] = []
        self._device: Any = None

    def load(self) -> None:
        from speechbrain.inference.classifiers import EncoderClassifier

        snap = self._snapshot()
        savedir = self.settings.scratch_dir / "speechbrain" / "lang-id-voxlingua107-ecapa"
        savedir.mkdir(parents=True, exist_ok=True)
        self._device = cuda_device()
        self._clf = EncoderClassifier.from_hparams(
            source=str(snap),
            savedir=str(savedir),
            overrides={"pretrained_path": str(snap)},
            run_opts={"device": str(self._device)},
        )
        encoder = self._clf.hparams.label_encoder
        self._codes = [iso_code(encoder.ind2lab[i]) for i in range(len(encoder.ind2lab))]

    def unload(self) -> None:
        self._clf = None
        free_cuda()

    def identify(self, audio: np.ndarray) -> LanguageGuess:
        import torch

        wav = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))[None]
        with torch.inference_mode():
            out_prob, _score, _index, _text = self._clf.classify_batch(wav.to(self._device))
        probs = out_prob.exp()[0].float().cpu().numpy()
        top = np.argsort(probs)[::-1][:3]
        scores = {self._codes[i]: round(float(probs[i]), 4) for i in top}
        best = self._codes[int(top[0])]
        return LanguageGuess(
            start_s=0.0,
            end_s=audio.size / self.sample_rate,
            language=best,
            confidence=float(probs[top[0]]),
            scores=scores,
        )
