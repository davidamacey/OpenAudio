"""
Speaker Schemas

Pydantic schemas for speaker API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class SpeakerBase(BaseModel):
    """Base speaker schema."""

    name: str = Field(..., min_length=1, max_length=255)


class SpeakerCreate(SpeakerBase):
    """Schema for creating a speaker."""

    file_id: UUID | None = None
    collection_id: UUID | None = None


class SpeakerUpdate(BaseModel):
    """Schema for updating a speaker."""

    name: str | None = Field(None, min_length=1, max_length=255)
    verified: bool | None = None
    metadata: dict[str, Any] | None = None


class SpeakerResponse(BaseModel):
    """Schema for speaker response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    verified: bool = False
    file_id: UUID | None = None
    collection_id: UUID | None = None
    total_speaking_time: float = 0.0
    segment_count: int = 0
    has_embedding: bool = False
    created_at: datetime
    updated_at: datetime
    metadata: dict[str, Any] | None = None


class SegmentInSpeaker(BaseModel):
    """Schema for segment in speaker response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_id: UUID
    start_time: float
    end_time: float
    confidence: float | None = None


class SpeakerWithSegments(SpeakerResponse):
    """Schema for speaker with segments."""

    segments: list[SegmentInSpeaker] = []


class SpeakerMatchResponse(BaseModel):
    """Schema for speaker match response."""

    speaker_id: UUID
    name: str
    similarity: float
    file_id: UUID | None = None
