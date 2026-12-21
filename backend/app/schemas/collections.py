"""Collections, clustering and alignment requests."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import Wire


class Collection(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    recording_count: int
    alignment: dict[str, float] | None = None
    created_at: datetime
    updated_at: datetime


class CollectionCreate(Wire):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class CollectionUpdate(Wire):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class ClusterRequest(Wire):
    threshold: float = Field(default=0.7, gt=0.0, lt=1.0)


class AlignRequest(Wire):
    method: Literal["correlation", "transient", "timestamp"] = "correlation"
    reference_id: UUID | None = None
