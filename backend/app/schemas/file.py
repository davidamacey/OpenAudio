"""
File Schemas

Pydantic schemas for file API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator


class AudioFileBase(BaseModel):
    """Base audio file schema."""

    name: str = Field(..., min_length=1, max_length=255)


class AudioFileCreate(AudioFileBase):
    """Schema for creating a file record."""

    collection_id: UUID | None = None


class AudioFileUpdate(BaseModel):
    """Schema for updating a file."""

    name: str | None = Field(None, min_length=1, max_length=255)
    collection_id: UUID | None = None
    metadata: dict[str, Any] | None = Field(
        None, validation_alias=AliasChoices("file_metadata", "metadata")
    )


class AudioFileResponse(BaseModel):
    """Schema for file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    original_filename: str
    file_format: str
    file_size: int
    duration: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    collection_id: UUID | None = None
    created_at: datetime
    updated_at: datetime
    metadata: dict[str, Any] | None = Field(
        None, validation_alias=AliasChoices("file_metadata", "metadata")
    )
    is_duplicate: bool = False


class SpeakerInFile(BaseModel):
    """Schema for speaker in file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    verified: bool = False
    total_speaking_time: float = 0.0
    segment_count: int = 0

    @field_validator("total_speaking_time", mode="before")
    @classmethod
    def coerce_speaking_time(cls, v: Any) -> float:
        return float(v) if v is not None else 0.0

    @field_validator("segment_count", mode="before")
    @classmethod
    def coerce_segment_count(cls, v: Any) -> int:
        return int(v) if v is not None else 0


class SegmentInFile(BaseModel):
    """Schema for segment in file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    speaker_id: UUID
    start_time: float
    end_time: float
    confidence: float | None = None


class EventInFile(BaseModel):
    """Schema for event in file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    label: str
    category: str | None = None
    start_time: float
    end_time: float
    confidence: float | None = None
    model: str | None = None


class VadSegmentInFile(BaseModel):
    """Schema for VAD segment in file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    start_time: float
    end_time: float
    confidence: float | None = None
    is_speech: bool = True


class EmotionSegmentInFile(BaseModel):
    """Schema for emotion segment in file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    start_time: float
    end_time: float
    emotion: str
    confidence: float | None = None
    scores: dict[str, float] | None = None


class AudioFileWithAnalysis(AudioFileResponse):
    """Schema for file with analysis results."""

    speakers: list[SpeakerInFile] = []
    segments: list[SegmentInFile] = []
    events: list[EventInFile] = []
    vad_segments: list[VadSegmentInFile] = []
    emotion_segments: list[EmotionSegmentInFile] = []
