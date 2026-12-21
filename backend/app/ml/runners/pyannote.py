"""Speaker diarization with pyannote.audio 4.2 and `pyannote/speaker-diarization-community-1`.

API per pyannote.audio 4.2.0 (`core/pipeline.py`, `pipelines/speaker_diarization.py`) and the model
card: `Pipeline.from_pretrained(<snapshot dir>)`, `pipeline.to(torch.device("cuda"))`, call with
`{"waveform": (channel, time) tensor, "sample_rate": sr}`; the output carries
`speaker_diarization`, `exclusive_speaker_diarization` and `speaker_embeddings` whose row i belongs
to `speaker_diarization.labels()[i]` (rows may be zero for padded speakers). There is no fallback to
an older pipeline: a load failure fails the job (MO F8).
https://github.com/pyannote/pyannote-audio/tree/4.2.0,
https://huggingface.co/pyannote/speaker-diarization-community-1
"""

from __future__ import annotations

import os
from typing import Any

import numpy as np

from app.core.config import Settings
from app.db.enums import ModelTask
from app.ml.catalog import hf_snapshot
from app.ml.runners._common import MissingModel, cuda_device, free_cuda, snapshot_revision
from app.ml.runtime import Diarization, Span, Turn

REPO = "pyannote/speaker-diarization-community-1"
EMBEDDING_DIM = 256


def overlap_regions(turns: list[Turn]) -> list[Span]:
    """Time where two or more speakers' turns overlap, merged."""
    events = sorted([(t.start_s, 1) for t in turns] + [(t.end_s, -1) for t in turns])
    regions: list[Span] = []
    active = 0
    start = 0.0
    for time, delta in events:
        before = active
        active += delta
        if before < 2 <= active:
            start = time
        elif before >= 2 > active and time > start:
            if regions and abs(regions[-1].end_s - start) < 1e-6:
                regions[-1] = Span(regions[-1].start_s, time)
            else:
                regions.append(Span(start, time))
    return regions


def embeddings_by_label(labels: list[str], matrix: Any) -> dict[str, list[float]]:
    """Map pyannote's embedding rows to labels; zero rows and NaN rows are errors for real labels."""
    if matrix is None:
        raise RuntimeError("the diarization pipeline returned no speaker embeddings")
    arr = np.asarray(matrix, dtype=np.float32)
    out: dict[str, list[float]] = {}
    for i, label in enumerate(labels):
        if i >= arr.shape[0]:
            raise RuntimeError(f"no embedding row for {label}")
        row = arr[i]
        if row.shape[0] != EMBEDDING_DIM:
            raise RuntimeError(
                f"embedding for {label} has {row.shape[0]} dims, expected {EMBEDDING_DIM}"
            )
        if not np.all(np.isfinite(row)) or not np.any(row):
            raise RuntimeError(f"the embedding for {label} is empty")
        out[label] = row.tolist()
    return out


class PyannoteDiarizer:
    key = REPO
    task = ModelTask.diarization
    licence = "CC-BY-4.0"
    vram_gb = 2.0
    sample_rate = 16000

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._pipeline: Any = None

    def _snapshot(self) -> Any:
        snap = hf_snapshot(self.settings, REPO)
        if snap is None:
            raise MissingModel(f"{REPO} is not in the model store")
        return snap

    @property
    def revision(self) -> str:
        return snapshot_revision(self._snapshot())

    def load(self) -> None:
        os.environ.setdefault("PYANNOTE_METRICS_ENABLED", "0")
        from pyannote.audio import Pipeline

        pipeline = Pipeline.from_pretrained(str(self._snapshot()))
        if pipeline is None:
            raise RuntimeError(f"pyannote could not load {REPO} from the model store")
        # The default batches of 32 need several free GB; 8 costs little speed and fits a shared card.
        pipeline.segmentation_batch_size = pipeline.embedding_batch_size = 8
        self._pipeline = pipeline.to(cuda_device())

    def unload(self) -> None:
        self._pipeline = None
        free_cuda()

    def diarize(
        self,
        audio: np.ndarray,
        *,
        num_speakers: int | None,
        min_speakers: int | None,
        max_speakers: int | None,
    ) -> Diarization:
        import torch

        waveform = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))[None, :]
        output = self._pipeline(
            {"waveform": waveform, "sample_rate": self.sample_rate},
            num_speakers=num_speakers,
            min_speakers=min_speakers,
            max_speakers=max_speakers,
        )
        annotation = output.speaker_diarization
        turns = [
            Turn(start_s=float(seg.start), end_s=float(seg.end), speaker=str(label))
            for seg, _track, label in annotation.itertracks(yield_label=True)
            if seg.end > seg.start
        ]
        labels = [str(label) for label in annotation.labels()]
        spoken = {t.speaker for t in turns}
        embeddings = embeddings_by_label(labels, output.speaker_embeddings)
        return Diarization(
            turns=turns,
            overlaps=overlap_regions(turns),
            embeddings={k: v for k, v in embeddings.items() if k in spoken},
        )
