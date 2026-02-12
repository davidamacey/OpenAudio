"""
Collection Schemas

Pydantic schemas for collection API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class CollectionBase(BaseModel):
    """Base collection schema."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    metadata: dict[str, Any] | None = Field(
        None, validation_alias=AliasChoices("collection_metadata", "metadata")
    )


class CollectionCreate(CollectionBase):
    """Schema for creating a collection."""

    pass


class CollectionUpdate(BaseModel):
    """Schema for updating a collection."""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    metadata: dict[str, Any] | None = Field(
        None, validation_alias=AliasChoices("collection_metadata", "metadata")
    )


class CollectionResponse(CollectionBase):
    """Schema for collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
    file_count: int = 0
    total_duration: float = 0.0


class FileInCollection(BaseModel):
    """Schema for file in collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    original_filename: str = ""
    file_format: str
    file_size: int = 0
    duration: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    url: str = ""
    created_at: datetime


class SpeakerSegmentInCollection(BaseModel):
    """Schema for speaker segment in collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    start_time: float
    end_time: float
    confidence: float | None = None


class SpeakerInCollection(BaseModel):
    """Schema for speaker in collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    verified: bool = False
    file_id: UUID | None = None
    total_speaking_time: float = 0.0
    segment_count: int = 0
    segments: list[SpeakerSegmentInCollection] = []


class EventInCollection(BaseModel):
    """Schema for sound event in collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID | None = None
    label: str
    category: str | None = None
    start_time: float
    end_time: float
    confidence: float | None = None
    model: str | None = None


class VadSegmentInCollection(BaseModel):
    """Schema for VAD segment in collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    start_time: float
    end_time: float
    confidence: float | None = None
    is_speech: bool = True


class EmotionSegmentInCollection(BaseModel):
    """Schema for emotion segment in collection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    start_time: float
    end_time: float
    emotion: str
    confidence: float | None = None
    scores: dict[str, float] | None = None


class TrackAlignmentSchema(BaseModel):
    """Schema for track alignment."""

    file_id: UUID
    offset: float = 0.0
    gain: float = 1.0
    muted: bool = False
    solo: bool = False


class CollectionWithFiles(CollectionResponse):
    """Schema for collection with full data including files, speakers, events."""

    files: list[FileInCollection] = []
    speakers: list[SpeakerInCollection] = []
    events: list[EventInCollection] = []
    vad_segments: list[VadSegmentInCollection] = []
    emotion_segments: list[EmotionSegmentInCollection] = []
    alignments: list[TrackAlignmentSchema] = []
