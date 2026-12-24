"""Annotations (every time region), transcripts, label classes and label import."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.db.enums import Layer, Source
from app.schemas.common import Ref, Wire


class Annotation(BaseModel):
    id: UUID
    recording_id: UUID
    layer: Layer
    source: Source
    start_s: float
    end_s: float
    label: str | None = None
    label_class_id: UUID | None = None
    speaker_id: UUID | None = None
    confidence: float | None = None
    attrs: dict[str, Any]
    model_key: str | None = None
    # Kept from stored scores at another threshold, not found by the model's own analysis.
    approximate: bool = False
    edited_at: datetime | None = None
    edited_by: str | None = None
    created_at: datetime


class _Span(Wire):
    @model_validator(mode="after")
    def _ordered(self) -> _Span:
        start = getattr(self, "start_s", None)
        end = getattr(self, "end_s", None)
        if start is not None and end is not None and end <= start:
            raise ValueError("end_s must be after start_s")
        return self


class AnnotationCreate(_Span):
    layer: Layer = Layer.label
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    label: str | None = Field(default=None, max_length=500)
    label_class_id: UUID | None = None
    speaker_id: UUID | None = None
    attrs: dict[str, Any] = Field(default_factory=dict)


class AnnotationUpdate(_Span):
    """Fields left out are unchanged; `null` clears a nullable link."""

    layer: Layer | None = None
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    label: str | None = Field(default=None, max_length=500)
    label_class_id: UUID | None = None
    speaker_id: UUID | None = None
    attrs: dict[str, Any] | None = None


class SplitAt(Wire):
    at_s: float = Field(gt=0)


class MergeIds(Wire):
    ids: list[UUID] = Field(min_length=2, max_length=500)


class BulkSet(Wire):
    label: str | None = Field(default=None, max_length=500)
    label_class_id: UUID | None = None
    speaker_id: UUID | None = None
    layer: Layer | None = None


class BulkRequest(Wire):
    """Exactly one of `set`, `delete` or `accept` (accept marks model rows as reviewed)."""

    ids: list[UUID] = Field(min_length=1, max_length=5000)
    set: BulkSet | None = None
    delete: bool = False
    accept: bool = False

    @model_validator(mode="after")
    def _one_action(self) -> BulkRequest:
        actions = [self.set is not None, self.delete, self.accept]
        if sum(actions) != 1:
            raise ValueError("give exactly one of set, delete or accept")
        return self


class BulkResult(BaseModel):
    count: int


class ReviewItem(BaseModel):
    annotation: Annotation
    recording: Ref


class Word(BaseModel):
    idx: int
    start_s: float
    end_s: float
    word: str
    confidence: float | None = None
    speaker_id: UUID | None = None


class TranscriptSegment(BaseModel):
    annotation: Annotation
    words: list[Word]


LabelFormat = Literal["rttm", "audacity", "csv", "json", "srt", "vtt", "textgrid"]


class LabelImportResult(BaseModel):
    imported: int
    format: LabelFormat


class LabelClass(BaseModel):
    id: UUID
    name: str
    description: str | None = None
    color_index: int
    hotkey: str | None = None


class LabelClassCreate(Wire):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    color_index: int = Field(default=0, ge=0, le=31)
    hotkey: str | None = Field(default=None, min_length=1, max_length=1, pattern=r"^[0-9a-z]$")


class LabelClassUpdate(Wire):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    color_index: int | None = Field(default=None, ge=0, le=31)
    hotkey: str | None = Field(default=None, min_length=1, max_length=1, pattern=r"^[0-9a-z]$")
