"""Shapes shared by every resource: pages, errors, id lists."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

MAX_PAGE = 200
MAX_BULK_DELETE = 500
Limit = Annotated[int, Field(ge=1, le=MAX_PAGE)]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None


class ErrorBody(BaseModel):
    detail: str
    code: str


class IdList(Wire):
    ids: list[UUID] = Field(min_length=1, max_length=1000)


class DeleteIds(Wire):
    ids: list[UUID] = Field(min_length=1, max_length=MAX_BULK_DELETE)


class Count(BaseModel):
    count: int


class Ref(BaseModel):
    """A link to another resource: its public id and display name."""

    id: UUID
    name: str
