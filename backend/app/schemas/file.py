"""
File Schemas

Pydantic schemas for file API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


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
    metadata: dict[str, Any] | None = None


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
    metadata: dict[str, Any] | None = None


class SpeakerInFile(BaseModel):
    """Schema for speaker in file response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    verified: bool = False
    total_speaking_time: float = 0.0
    segment_count: int = 0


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


class AudioFileWithAnalysis(AudioFileResponse):
    """Schema for file with analysis results."""

    speakers: list[SpeakerInFile] = []
    segments: list[SegmentInFile] = []
    events: list[EventInFile] = []
