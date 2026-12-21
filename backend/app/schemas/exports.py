"""Export requests: labels, audio, stems, speaker clips, collections, voice datasets."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.db.enums import Layer
from app.schemas.common import Wire

ExportKind = Literal["labels", "audio", "stems", "speaker_clips", "collection", "voice_dataset"]
ExportFormat = Literal[
    "rttm", "audacity", "csv", "json", "srt", "vtt", "textgrid", "wav", "flac", "mp3", "zip"
]
LABEL_FORMATS = frozenset({"rttm", "audacity", "csv", "json", "srt", "vtt", "textgrid"})
AUDIO_FORMATS = frozenset({"wav", "flac", "mp3"})


class ExportRequest(Wire):
    recording_ids: list[UUID] = Field(default_factory=list, max_length=500)
    collection_id: UUID | None = None
    kind: ExportKind
    format: ExportFormat
    layers: list[Layer] | None = None
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    speaker_id: UUID | None = None
    sample_rate: int | None = Field(default=None, ge=8000, le=192000)

    @model_validator(mode="after")
    def _consistent(self) -> ExportRequest:
        if self.kind == "collection":
            if self.collection_id is None:
                raise ValueError("a collection export needs collection_id")
        elif not self.recording_ids:
            raise ValueError("give recording_ids")
        if self.kind == "labels" and self.format not in LABEL_FORMATS:
            raise ValueError(f"labels export formats: {sorted(LABEL_FORMATS)}")
        if self.kind == "audio" and self.format not in AUDIO_FORMATS:
            raise ValueError(f"audio export formats: {sorted(AUDIO_FORMATS)}")
        if self.kind in {"stems", "speaker_clips", "collection", "voice_dataset"} and (
            self.format != "zip"
        ):
            raise ValueError(f"a {self.kind} export is a zip")
        if self.kind == "voice_dataset" and self.speaker_id is None:
            raise ValueError("a voice dataset needs speaker_id")
        if self.start_s is not None and self.end_s is not None and self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        return self
