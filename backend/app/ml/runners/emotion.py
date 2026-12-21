"""Speech emotion with emotion2vec+ large through FunASR 1.4.

Per FunASR 1.4.30 (`models/emotion2vec/model.py`) and the model card: `AutoModel(model=<dir>,
device="cuda:0", disable_update=True)`, `generate(wav, granularity="utterance",
extract_embedding=False)` returns `[{"key", "labels", "scores"}]` over 9 classes named like
`生气/angry`; input is 16 kHz. We keep the English half of each label and skip `<unk>`.
Segments shorter than `min_seconds` get no row at all, never a made-up "neutral" (BE M4).
https://huggingface.co/emotion2vec/emotion2vec_plus_large
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import MissingModel, file_revision, free_cuda
from app.ml.runtime import Emotion


def english(label: str) -> str:
    return label.split("/")[-1].strip()


def to_emotion(result: dict[str, Any]) -> Emotion:
    scores = {
        english(lbl): float(score)
        for lbl, score in zip(result["labels"], result["scores"], strict=True)
        if english(lbl) not in ("<unk>", "")
    }
    if not scores:
        raise RuntimeError("emotion2vec returned no classes")
    best = max(scores, key=lambda k: scores[k])
    return Emotion(label=best, confidence=scores[best], scores=scores)


class Emotion2Vec:
    key = "emotion2vec/emotion2vec_plus_large"
    task = ModelTask.emotion
    licence = "emotion2vec model licence (see the model card)"
    vram_gb = 2.0
    sample_rate = 16000
    # Below ~0.5 s the utterance classifier has too little speech to mean anything.
    min_seconds = 0.5

    def __init__(self, settings: Settings) -> None:
        self.path = settings.emotion2vec_dir
        self._model: Any = None

    @property
    def revision(self) -> str:
        weights = self.path / "model.pt"
        return file_revision(weights) if weights.is_file() else "unknown"

    def load(self) -> None:
        if not self.path.is_dir():
            raise MissingModel(f"emotion2vec+ large not found at {self.path} (EMOTION2VEC_DIR)")
        from funasr import AutoModel

        self._model = AutoModel(model=str(self.path), device="cuda:0", disable_update=True)

    def unload(self) -> None:
        self._model = None
        free_cuda()

    def classify(self, audio: np.ndarray) -> Emotion:
        results = self._model.generate(
            np.ascontiguousarray(audio, dtype=np.float32),
            granularity="utterance",
            extract_embedding=False,
        )
        return to_emotion(results[0])
