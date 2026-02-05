"""
Task Schemas

Pydantic schemas for task API requests and responses.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TaskResponse(BaseModel):
    """Schema for task response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_type: str
    status: str
    progress: float = 0.0
    file_id: UUID | None = None
    created_at: datetime
    updated_at: datetime


class TaskStatusResponse(BaseModel):
    """Schema for detailed task status response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_type: str
    status: str
    progress: float = 0.0
    file_id: UUID | None = None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error: str | None = None
    result: dict[str, Any] | None = None
    celery_info: dict[str, Any] | None = None
