"""Shapes shared by every resource: pages, errors, id lists."""

from __future__ import annotations

from typing import Annotated, Generic, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

MAX_PAGE = 200
Limit = Annotated[int, Field(ge=1, le=MAX_PAGE)]


class Wire(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None = None


class ErrorBody(BaseModel):
    detail: str
    code: str


class IdList(Wire):
    ids: list[UUID] = Field(min_length=1, max_length=1000)


class Count(BaseModel):
    count: int


class Ref(BaseModel):
    """A link to another resource: its public id and display name."""

    id: UUID
    name: str
