"""The "listen" engine: Voxtral Mini 3B hears the audio, captions it and answers questions.

Per transformers 5.27.1 (`docs/source/en/model_doc/voxtral.md`, `processing_voxtral.py`) and the
model card: `VoxtralForConditionalGeneration` and `AutoProcessor` from the local snapshot in bf16; a
chat message's audio item is a `url`, `path` or `base64` (not an array), so the audio goes in as an
in-memory WAV in base64; `apply_chat_template` builds the inputs; only the new tokens are decoded. The
card suggests temperature 0.2 and top_p 0.95 for understanding and about 9.5 GB of GPU memory.
https://huggingface.co/mistralai/Voxtral-Mini-3B-2507
"""

from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np
import soundfile as sf

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import HubSnapshot, free_cuda

REPO = "mistralai/Voxtral-Mini-3B-2507"
MAX_NEW_TOKENS = 500


def wav_base64(audio: np.ndarray, sample_rate: int) -> str:
    buf = io.BytesIO()
    sf.write(buf, np.ascontiguousarray(audio, dtype=np.float32), sample_rate, format="WAV")
    return base64.b64encode(buf.getvalue()).decode("ascii")


class VoxtralListener(HubSnapshot):
    key = REPO
    repo = REPO
    task = ModelTask.captioning
    licence = "Apache-2.0"
    vram_gb = 10.5
    sample_rate = 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.max_audio_s = settings.ask_max_audio_s
        self._model: Any = None
        self._processor: Any = None

    def load(self) -> None:
        import torch
        from transformers import AutoProcessor, VoxtralForConditionalGeneration

        snap = self._snapshot()
        # A local snapshot pinned by its commit; nothing is fetched (HF_HUB_OFFLINE=1).
        self._processor = AutoProcessor.from_pretrained(
            str(snap), revision=snap.name, local_files_only=True
        )
        self._model = VoxtralForConditionalGeneration.from_pretrained(
            str(snap),
            revision=snap.name,
            dtype=torch.bfloat16,
            device_map="cuda:0",
            local_files_only=True,
            # The extra GPU kernels are downloaded at first use, and the containers are offline.
            use_kernels=False,
        ).eval()

    def unload(self) -> None:
        self._model = None
        self._processor = None
        free_cuda()

    def generate(self, audio: np.ndarray | None, prompt: str, context: str) -> str:
        import torch

        if audio is None or audio.size == 0:
            raise ValueError("the listen engine needs audio")
        text = f"{context}\n\n{prompt}" if context else prompt
        conversation = [
            {
                "role": "user",
                "content": [
                    {"type": "audio", "base64": wav_base64(audio, self.sample_rate)},
                    {"type": "text", "text": text},
                ],
            }
        ]
        inputs = self._processor.apply_chat_template(conversation).to(
            self._model.device, dtype=torch.bfloat16
        )
        with torch.inference_mode():
            out = self._model.generate(
                **inputs,
                max_new_tokens=MAX_NEW_TOKENS,
                do_sample=True,
                temperature=0.2,
                top_p=0.95,
            )
        new = out[:, inputs.input_ids.shape[1] :]
        return str(self._processor.batch_decode(new, skip_special_tokens=True)[0]).strip()
