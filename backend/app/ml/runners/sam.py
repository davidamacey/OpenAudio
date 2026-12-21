"""Text-prompted source separation with SAM Audio (facebookresearch/sam-audio @ bb4c6999).

Per the repo at that commit (README, `model/base.py`, `model/model.py`, `processor.py`):
`SAMAudioProcessor.from_pretrained(dir)`; `SAMAudio._from_pretrained(model_id=dir, ...)` called
directly because its `from_pretrained` passes `proxies`/`resume_download`, which huggingface_hub 1.x
no longer provides; `visual_ranker`, `text_ranker` and `span_predictor` set to None override the
config, so neither the ImageBind ranker nor the judge is built or fetched. `processor(descriptions=
[prompt], audios=[(1, time) tensor at 48 kHz])`, then `model.separate(batch, predict_spans=False,
reranking_candidates=1)`; `result.target[0]` and `result.residual[0]` are 1-D tensors. Lite mode
(.claude/rules/sam-audio-lite.md): the vision encoder is removed and `_get_video_features` returns
zeros; bfloat16; 25 s chunks.
https://github.com/facebookresearch/sam-audio/tree/bb4c6999d2677c7402360e426afc01ddfad6dce0
"""

from __future__ import annotations

import types
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.catalog import hf_snapshot
from app.ml.runners._common import MissingModel, cuda_device, free_cuda, snapshot_revision
from app.ml.runtime import Separation


def make_lite(model: Any) -> None:
    vision = getattr(model, "vision_encoder", None)
    dim = 1024
    if vision is not None:
        dim = int(getattr(vision, "dim", getattr(vision, "embed_dim", 1024)))
        del model.vision_encoder
    model._vision_encoder_dim = dim

    def _no_video(self: Any, _video: Any, audio_features: Any) -> Any:
        batch, frames, _ = audio_features.shape
        return audio_features.new_zeros(batch, self._vision_encoder_dim, frames)

    model._get_video_features = types.MethodType(_no_video, model)
    for name in ("visual_ranker", "text_ranker", "span_predictor", "span_predictor_transform"):
        if getattr(model, name, None) is not None:
            setattr(model, name, None)


class _SamAudio:
    repo: str
    key: str
    vram_gb: float
    task = ModelTask.separation
    licence = "SAM License"
    chunk_s = 25.0

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None
        self._processor: Any = None
        self.sample_rate = 48000

    def _snapshot(self) -> Path:
        snap = hf_snapshot(self.settings, self.repo)
        if snap is None or not (snap / "checkpoint.pt").exists():
            raise MissingModel(f"{self.repo} is not in the model store")
        return snap

    @property
    def revision(self) -> str:
        return snapshot_revision(self._snapshot())

    def load(self) -> None:
        import torch
        from sam_audio import SAMAudio, SAMAudioProcessor

        path = str(self._snapshot())
        self._processor = SAMAudioProcessor.from_pretrained(path)
        self.sample_rate = int(getattr(self._processor, "audio_sampling_rate", 48000))
        model = SAMAudio._from_pretrained(
            model_id=path,
            cache_dir=None,
            force_download=False,
            proxies=None,
            resume_download=False,
            local_files_only=True,
            token=None,
            visual_ranker=None,
            text_ranker=None,
            span_predictor=None,
        )
        make_lite(model)
        free_cuda()
        self._model = model.eval().to(cuda_device(), torch.bfloat16)

    def unload(self) -> None:
        self._model = None
        self._processor = None
        free_cuda()

    def separate(self, audio: np.ndarray, prompt: str) -> Separation:
        import torch

        tensor = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))[None, :]
        batch = self._processor(descriptions=[prompt], audios=[tensor]).to(self._model.device)
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16):
            result = self._model.separate(batch, predict_spans=False, reranking_candidates=1)
        target = result.target[0].clamp(-1, 1).float().cpu().numpy()
        residual = result.residual[0].clamp(-1, 1).float().cpu().numpy()
        del batch, result
        free_cuda()
        return Separation(target=target, residual=residual, sample_rate=self.sample_rate)


class SamSmall(_SamAudio):
    repo = key = "facebook/sam-audio-small"
    vram_gb = 3.5


class SamBase(_SamAudio):
    repo = key = "facebook/sam-audio-base"
    vram_gb = 5.0
