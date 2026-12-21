"""Sound event tagging with CED-base (mispeech/ced-base, AudioSet-2M mAP 50.0).

Per the model repo (commit db3e14a8): `AutoFeatureExtractor` + `AutoModelForAudioClassification`
with `trust_remote_code=True`, 16 kHz input, 527 AudioSet classes. With mean pooling the model's
head already applies a sigmoid, so `logits` are probabilities and are not squashed again. Class
names come from `config.id2label`, which the remote config fills from `topel/ConvNeXt-Tiny-AT`'s
`class_labels_indices.csv`; that file must be in the store, and numeric or missing names fail the
job instead of storing `class_N` labels (BE M4). The model chunks audio over ~10.1 s itself in a
way that drops a chunk at exact multiples, so we feed one 10 s window at a time, batch 1.
https://huggingface.co/mispeech/ced-base
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.catalog import hf_snapshot
from app.ml.runners._common import MissingModel, cuda_device, free_cuda, snapshot_revision

REPO = "mispeech/ced-base"


def check_labels(id2label: dict[int, str]) -> dict[int, str]:
    names = {int(k): str(v) for k, v in id2label.items()}
    if len(names) < 500 or any(
        v.strip() == "" or v.startswith("LABEL_") or v.isdigit() for v in names.values()
    ):
        raise RuntimeError(
            "CED has no AudioSet class names (topel/ConvNeXt-Tiny-AT class_labels_indices.csv is "
            "missing from the model store); refusing to store numbered labels"
        )
    return names


class CedTagger:
    key = REPO
    task = ModelTask.events
    licence = "Apache-2.0"
    vram_gb = 1.0
    sample_rate = 16000
    window_s = 10.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None
        self._extractor: Any = None
        self._labels: dict[int, str] = {}

    def _snapshot(self) -> Any:
        snap = hf_snapshot(self.settings, REPO)
        if snap is None:
            raise MissingModel(f"{REPO} is not in the model store")
        return snap

    @property
    def revision(self) -> str:
        return snapshot_revision(self._snapshot())

    def load(self) -> None:
        from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

        snap = self._snapshot()
        # A local snapshot pinned by its commit; nothing is fetched (HF_HUB_OFFLINE=1).
        self._extractor = AutoFeatureExtractor.from_pretrained(
            str(snap), revision=snap.name, local_files_only=True, trust_remote_code=True
        )
        model = AutoModelForAudioClassification.from_pretrained(
            str(snap), revision=snap.name, local_files_only=True, trust_remote_code=True
        )
        self._labels = check_labels(model.config.id2label)
        self._model = model.eval().to(cuda_device())

    def unload(self) -> None:
        self._model = None
        self._extractor = None
        free_cuda()

    def tag_window(self, audio: np.ndarray) -> dict[str, float]:
        import torch

        inputs = self._extractor(
            np.ascontiguousarray(audio, dtype=np.float32),
            sampling_rate=self.sample_rate,
            return_tensors="pt",
        )
        with torch.inference_mode():
            probs = self._model(**{k: v.to(self._model.device) for k, v in inputs.items()}).logits
        row = probs[0].float().cpu().numpy()
        return {self._labels[i]: float(p) for i, p in enumerate(row)}
