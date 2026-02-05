"""
Collection Schemas

Pydantic schemas for collection API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CollectionBase(BaseModel):
    """Base collection schema."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str | None = None
    metadata: dict[str, Any] | None = None


class CollectionCreate(CollectionBase):
    """Schema for creating a collection."""

    pass


class CollectionUpdate(BaseModel):
    """Schema for updating a collection."""

    name: str | None = Field(None, min_length=1, max_length=255)
    description: str | None = None
    metadata: dict[str, Any] | None = None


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
    file_format: str
    duration: float | None = None
    created_at: datetime


class CollectionWithFiles(CollectionResponse):
    """Schema for collection with files list."""

    files: list[FileInCollection] = []
