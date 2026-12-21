"""Audio and text in one space with CLAP2-L (laion/clap2-large-audioxl-s1B, 960 dims) via open_clip.

Per open_clip_torch 4.3.0 (`factory.py`, `clap_model.py`, `audio/`) and the model card:
`create_model_from_pretrained("local-dir:<snapshot>")` returns the model and a preprocessing factory;
calling the factory once gives a function that turns `(audio [channels, samples], sample_rate)` into
log-mel patches (mono, 32 kHz, variable length), padded into a batch with `pad_sequence`.
`encode_audio` / `encode_text` with `normalize=True` give unit rows. Clips were at most 30 s in
training; we embed 10 s windows. The text tower is case-sensitive, so all-caps queries are lowered.
https://huggingface.co/laion/clap2-large-audioxl-s1B

Runs on the GPU in the GPU worker and on the CPU in the query worker (text only).
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import HubSnapshot, free_cuda

REPO = "laion/clap2-large-audioxl-s1B"


def query_text(text: str) -> str:
    stripped = text.strip()
    return stripped.lower() if stripped.isupper() else stripped


class Clap2Embedder(HubSnapshot):
    key = REPO
    repo = REPO
    task = ModelTask.audio_embedding
    licence = "Apache-2.0"
    vram_gb = 2.0
    sample_rate = 32000
    window_s = 10.0
    dim = 960

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None
        self._tokenizer: Any = None
        self._patchify: Any = None
        self._device = "cpu"

    def load(self) -> None:
        import open_clip
        import torch

        source = f"local-dir:{self._snapshot()}"
        self._device = "cuda" if torch.cuda.is_available() else "cpu"
        model, factory = open_clip.create_model_from_pretrained(source, device=self._device)
        self._model = model.eval()
        self._tokenizer = open_clip.get_tokenizer(source)
        self._patchify = factory()

    def unload(self) -> None:
        self._model = None
        self._tokenizer = None
        self._patchify = None
        free_cuda()

    def embed_audio(self, windows: list[np.ndarray]) -> np.ndarray:
        import torch
        from torch.nn.utils.rnn import pad_sequence

        if not windows:
            return np.zeros((0, self.dim), np.float32)
        items = [
            self._patchify(
                (
                    torch.from_numpy(np.ascontiguousarray(w, dtype=np.float32))[None],
                    self.sample_rate,
                )
            )
            for w in windows
        ]
        batch = {
            k: pad_sequence([item[k] for item in items], batch_first=True).to(self._device)
            for k in items[0]
        }
        with torch.inference_mode():
            out = self._model.encode_audio(batch, normalize=True)
        return np.asarray(out.float().cpu().numpy(), dtype=np.float32)

    def embed_text(self, texts: list[str]) -> np.ndarray:
        import torch

        tokens = self._tokenizer([query_text(t) for t in texts]).to(self._device)
        with torch.inference_mode():
            out = self._model.encode_text(tokens, normalize=True)
        return np.asarray(out.float().cpu().numpy(), dtype=np.float32)
