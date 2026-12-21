"""Transcription with Whisper large-v3-turbo through the transformers 5 ASR pipeline.

The fallback for languages Parakeet lacks and for a Parakeet load failure. Per transformers 5
(`pipelines/automatic_speech_recognition.py`): `pipeline("automatic-speech-recognition", model=...,
dtype=torch.float16, device="cuda:0")`, called with a fresh `{"raw", "sampling_rate"}` dict (the
pipeline pops keys), `return_timestamps="word"`, `chunk_length_s=30`; the result is `{"text",
"chunks": [{"text", "timestamp": (start, end)}]}` where the last end may be None.
https://huggingface.co/openai/whisper-large-v3-turbo
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.catalog import hf_snapshot
from app.ml.runners._common import MissingModel, free_cuda, snapshot_revision
from app.ml.runners.parakeet import segments_from_words
from app.ml.runtime import AudioInput, Transcript, Word

REPO = "openai/whisper-large-v3-turbo"


def words_from_chunks(chunks: list[dict[str, Any]], duration_s: float) -> list[Word]:
    words: list[Word] = []
    for chunk in chunks:
        start, end = chunk.get("timestamp") or (None, None)
        if start is None:
            continue
        end = float(end) if end is not None else min(duration_s, float(start) + 0.5)
        text = str(chunk.get("text", "")).strip()
        if text and end > float(start):
            words.append(Word(start_s=float(start), end_s=end, word=text))
    return words


class WhisperTranscriber:
    key = REPO
    task = ModelTask.transcription
    licence = "MIT"
    vram_gb = 5.0
    sample_rate = 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._pipe: Any = None

    def _snapshot(self) -> Path:
        snap = hf_snapshot(self.settings, REPO)
        if snap is None:
            raise MissingModel(f"{REPO} is not in the model store")
        return snap

    @property
    def revision(self) -> str:
        return snapshot_revision(self._snapshot())

    def load(self) -> None:
        import torch
        from transformers import pipeline

        self._pipe = pipeline(
            "automatic-speech-recognition",
            model=str(self._snapshot()),
            dtype=torch.float16,
            device="cuda:0",
        )

    def unload(self) -> None:
        self._pipe = None
        free_cuda()

    def transcribe(self, item: AudioInput) -> Transcript:
        audio, language = item.audio, item.language
        kwargs: dict[str, Any] = {"task": "transcribe"}
        if language:
            kwargs["language"] = language
        out = self._pipe(
            {
                "raw": np.ascontiguousarray(audio, dtype=np.float32),
                "sampling_rate": self.sample_rate,
            },
            return_timestamps="word",
            chunk_length_s=30,
            batch_size=8,
            generate_kwargs=kwargs,
        )
        words = words_from_chunks(out.get("chunks", []), audio.size / self.sample_rate)
        return Transcript(
            language=language, segments=segments_from_words(words), model_key=self.key
        )
