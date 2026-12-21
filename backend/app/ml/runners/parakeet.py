"""Transcription with NVIDIA Parakeet-TDT 0.6B v3 (NeMo 3.1), word timestamps included.

Per the model card and NeMo 3.1.0 (`rnnt_models.py`, `transcription.py`): `ASRModel.restore_from(
restore_path=<.nemo>, map_location=cuda)`, `transcribe([np.ndarray 16 kHz mono], batch_size=1,
timestamps=True)` returns hypotheses with `.text` and `.timestamp["word"]` entries
`{"word", "start", "end"}` in seconds. 25 European languages, detected automatically.
https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.catalog import hf_snapshot
from app.ml.runners._common import MissingModel, cuda_device, free_cuda, snapshot_revision
from app.ml.runtime import AudioInput, Segment, Transcript, Word

REPO = "nvidia/parakeet-tdt-0.6b-v3"
LANGUAGES = frozenset(
    [
        "bg",
        "hr",
        "cs",
        "da",
        "nl",
        "en",
        "et",
        "fi",
        "fr",
        "de",
        "el",
        "hu",
        "it",
        "lv",
        "lt",
        "mt",
        "pl",
        "pt",
        "ro",
        "sk",
        "sl",
        "es",
        "sv",
        "ru",
        "uk",
    ]
)
# Long audio goes through in pieces cut at this length (the model card's guidance for full
# attention is up to 24 min; shorter pieces keep memory flat).
CHUNK_S = 600.0


def words_from_hypothesis(hyp: Any, offset_s: float) -> list[Word]:
    stamps = (getattr(hyp, "timestamp", None) or {}).get("word") or []
    return [
        Word(
            start_s=offset_s + float(w["start"]),
            end_s=offset_s + float(w["end"]),
            word=str(w["word"]),
        )
        for w in stamps
        if float(w["end"]) >= float(w["start"])
    ]


def segments_from_words(
    words: list[Word], max_gap_s: float = 0.8, max_len_s: float = 30.0
) -> list[Segment]:
    """Group words into sentence-like segments at pauses, sentence ends or a length cap."""
    segments: list[Segment] = []
    current: list[Word] = []
    for w in words:
        if current and (
            w.start_s - current[-1].end_s > max_gap_s
            or w.end_s - current[0].start_s > max_len_s
            or current[-1].word.endswith((".", "?", "!"))
        ):
            segments.append(_segment(current))
            current = []
        current.append(w)
    if current:
        segments.append(_segment(current))
    return segments


def _segment(words: list[Word]) -> Segment:
    return Segment(
        start_s=words[0].start_s,
        end_s=max(words[-1].end_s, words[0].start_s + 0.01),
        text=" ".join(w.word for w in words),
        words=list(words),
    )


class ParakeetTranscriber:
    key = REPO
    task = ModelTask.transcription
    licence = "CC-BY-4.0"
    vram_gb = 3.0
    sample_rate = 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._model: Any = None

    def _nemo_file(self) -> Path:
        snap = hf_snapshot(self.settings, REPO)
        files = sorted(snap.glob("*.nemo")) if snap else []
        if not files:
            raise MissingModel(f"{REPO} (.nemo) is not in the model store")
        return files[0]

    @property
    def revision(self) -> str:
        return snapshot_revision(self._nemo_file().parent)

    def load(self) -> None:
        import nemo.collections.asr as nemo_asr

        self._model = nemo_asr.models.ASRModel.restore_from(
            restore_path=str(self._nemo_file()), map_location=cuda_device()
        ).eval()

    def unload(self) -> None:
        self._model = None
        free_cuda()

    def transcribe(self, item: AudioInput) -> Transcript:
        audio, language = item.audio, item.language
        chunk = int(CHUNK_S * self.sample_rate)
        words: list[Word] = []
        for start in range(0, max(1, audio.size), chunk):
            piece = np.ascontiguousarray(audio[start : start + chunk], dtype=np.float32)
            if piece.size < self.sample_rate // 10:
                continue
            hyps = self._model.transcribe([piece], batch_size=1, timestamps=True)
            words.extend(words_from_hypothesis(hyps[0], start / self.sample_rate))
        return Transcript(
            language=language, segments=segments_from_words(words), model_key=self.key
        )
