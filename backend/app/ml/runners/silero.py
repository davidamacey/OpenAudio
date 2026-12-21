"""Silero VAD 6 on onnxruntime (CPU), without torch.

The ONNX signature and the post-processing follow silero-vad v6.3 `src/silero_vad/utils_vad.py`
(OnnxWrapper and get_speech_timestamps): input (1, 64 + 512) with a 64-sample context, state
(2, 1, 128), sr int64; neg_threshold = threshold - 0.15; min speech 250 ms, min silence 100 ms,
speech pad 30 ms. https://github.com/snakers4/silero-vad/blob/v6.3/src/silero_vad/utils_vad.py
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.runners._common import MissingModel, file_revision
from app.ml.runtime import SpeechRegion

SAMPLE_RATE = 16000
WINDOW = 512
CONTEXT = 64


def speech_probabilities(session: Any, audio: np.ndarray) -> np.ndarray:
    """One probability per 512-sample window (the last window zero-padded)."""
    n = int(np.ceil(audio.size / WINDOW))
    padded = np.zeros(n * WINDOW, dtype=np.float32)
    padded[: audio.size] = audio
    state = np.zeros((2, 1, 128), dtype=np.float32)
    context = np.zeros((1, CONTEXT), dtype=np.float32)
    sr = np.array(SAMPLE_RATE, dtype=np.int64)
    probs = np.empty(n, dtype=np.float32)
    for i in range(n):
        chunk = padded[i * WINDOW : (i + 1) * WINDOW][None, :]
        x = np.concatenate([context, chunk], axis=1)
        out, state = session.run(None, {"input": x, "state": state, "sr": sr})
        probs[i] = float(out[0][0])
        context = x[:, -CONTEXT:]
    return probs


def regions_from_probabilities(
    probs: np.ndarray,
    n_samples: int,
    *,
    threshold: float = 0.5,
    min_speech_ms: int = 250,
    min_silence_ms: int = 100,
    speech_pad_ms: int = 30,
) -> list[SpeechRegion]:
    """Silero's get_speech_timestamps state machine, in samples, then padded and in seconds."""
    neg = max(threshold - 0.15, 0.01)
    min_speech = SAMPLE_RATE * min_speech_ms // 1000
    min_silence = SAMPLE_RATE * min_silence_ms // 1000
    pad = SAMPLE_RATE * speech_pad_ms // 1000
    spans: list[list[int]] = []
    confidences: list[list[float]] = []
    triggered = False
    start = 0
    temp_end = 0
    current: list[float] = []
    for i, p in enumerate(probs):
        cur = WINDOW * i
        if p >= threshold:
            temp_end = 0
            if not triggered:
                triggered = True
                start = cur
                current = []
        if triggered:
            current.append(float(p))
        if triggered and p < neg:
            if not temp_end:
                temp_end = cur
            if cur - temp_end >= min_silence:
                if temp_end - start > min_speech:
                    spans.append([start, temp_end])
                    confidences.append(current)
                triggered = False
                temp_end = 0
    if triggered and n_samples - start > min_speech:
        spans.append([start, n_samples])
        confidences.append(current)
    for i, span in enumerate(spans):
        if i == 0:
            span[0] = max(0, span[0] - pad)
        if i < len(spans) - 1:
            gap = spans[i + 1][0] - span[1]
            if gap < 2 * pad:
                span[1] += gap // 2
                spans[i + 1][0] = max(0, spans[i + 1][0] - gap // 2)
            else:
                span[1] = min(n_samples, span[1] + pad)
                spans[i + 1][0] = max(0, spans[i + 1][0] - pad)
        else:
            span[1] = min(n_samples, span[1] + pad)
    return [
        SpeechRegion(
            start_s=a / SAMPLE_RATE,
            end_s=b / SAMPLE_RATE,
            confidence=float(np.mean(c)) if c else None,
        )
        for (a, b), c in zip(spans, confidences, strict=True)
        if b > a
    ]


class SileroVad:
    key = "silero-vad-6"
    task = ModelTask.vad
    licence = "MIT"
    vram_gb = 0.0
    sample_rate = SAMPLE_RATE

    def __init__(self, settings: Settings) -> None:
        self.path = settings.silero_vad_path
        self._session: Any = None

    @property
    def revision(self) -> str:
        return file_revision(self.path)

    def load(self) -> None:
        import onnxruntime as ort

        if not self.path.is_file():
            raise MissingModel(f"Silero VAD ONNX not found at {self.path} (SILERO_VAD_PATH)")
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(self.path), sess_options=opts, providers=["CPUExecutionProvider"]
        )

    def unload(self) -> None:
        self._session = None

    def speech(self, audio: np.ndarray, threshold: float) -> list[SpeechRegion]:
        if self._session is None:
            self.load()
        probs = speech_probabilities(self._session, audio)
        return regions_from_probabilities(probs, audio.size, threshold=threshold)
