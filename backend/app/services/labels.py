"""Annotations: list, create, edit, split, merge, bulk, review, search, transcript, import."""

from __future__ import annotations

from typing import BinaryIO
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import Layer
from app.schemas.annotations import (
    Annotation,
    AnnotationCreate,
    AnnotationUpdate,
    BulkRequest,
    BulkResult,
    LabelFormat,
    LabelImportResult,
    ReviewItem,
    TranscriptSegment,
)
from app.schemas.common import Page


def list_annotations(
    db: Session, recording_id: UUID, *, layer: Layer | None, cursor: str | None, limit: int
) -> Page[Annotation]:
    raise NotImplementedError


def create_annotation(db: Session, recording_id: UUID, body: AnnotationCreate) -> Annotation:
    raise NotImplementedError


def update_annotation(db: Session, annotation_id: UUID, body: AnnotationUpdate) -> Annotation:
    raise NotImplementedError


def delete_annotation(db: Session, annotation_id: UUID) -> None:
    raise NotImplementedError


def split_annotation(db: Session, annotation_id: UUID, at_s: float) -> list[Annotation]:
    raise NotImplementedError


def merge_annotations(db: Session, ids: list[UUID]) -> Annotation:
    raise NotImplementedError


def bulk(db: Session, body: BulkRequest) -> BulkResult:
    raise NotImplementedError


def review(
    db: Session, *, layer: Layer | None, max_confidence: float, cursor: str | None, limit: int
) -> Page[ReviewItem]:
    raise NotImplementedError


def search(
    db: Session, q: str, *, layer: Layer | None, cursor: str | None, limit: int
) -> Page[ReviewItem]:
    raise NotImplementedError


def transcript(
    db: Session, recording_id: UUID, *, cursor: str | None, limit: int
) -> Page[TranscriptSegment]:
    raise NotImplementedError


def import_labels(
    db: Session,
    recording_id: UUID,
    fileobj: BinaryIO,
    fmt: LabelFormat,
    layer: Layer,
) -> LabelImportResult:
    raise NotImplementedError
