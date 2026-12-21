"""Labels: annotations, transcript, review queue, search, import, label classes."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, UploadFile, status

from app.api.deps import Db
from app.db.enums import Layer
from app.schemas.annotations import (
    Annotation,
    AnnotationCreate,
    AnnotationUpdate,
    BulkRequest,
    BulkResult,
    LabelClass,
    LabelClassCreate,
    LabelClassUpdate,
    LabelFormat,
    LabelImportResult,
    MergeIds,
    ReviewItem,
    SplitAt,
    TranscriptSegment,
)
from app.schemas.common import Limit, Page
from app.services import label_classes, labels

router = APIRouter(tags=["labels"])


@router.get("/recordings/{recording_id}/annotations")
def list_annotations(
    db: Db,
    recording_id: UUID,
    layer: Layer | None = None,
    cursor: str | None = None,
    limit: Limit = 200,
) -> Page[Annotation]:
    return labels.list_annotations(db, recording_id, layer=layer, cursor=cursor, limit=limit)


@router.post("/recordings/{recording_id}/annotations", status_code=status.HTTP_201_CREATED)
def create_annotation(db: Db, recording_id: UUID, body: AnnotationCreate) -> Annotation:
    return labels.create_annotation(db, recording_id, body)


@router.get("/recordings/{recording_id}/transcript")
def get_transcript(
    db: Db, recording_id: UUID, cursor: str | None = None, limit: Limit = 100
) -> Page[TranscriptSegment]:
    return labels.transcript(db, recording_id, cursor=cursor, limit=limit)


@router.post("/recordings/{recording_id}/labels/import")
def import_labels(
    db: Db,
    recording_id: UUID,
    file: Annotated[UploadFile, File()],
    format: Annotated[LabelFormat, Form()],
    layer: Annotated[Layer, Form()] = Layer.label,
) -> LabelImportResult:
    return labels.import_labels(db, recording_id, file.file, format, layer)


@router.patch("/annotations/{annotation_id}")
def update_annotation(db: Db, annotation_id: UUID, body: AnnotationUpdate) -> Annotation:
    return labels.update_annotation(db, annotation_id, body)


@router.delete("/annotations/{annotation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_annotation(db: Db, annotation_id: UUID) -> None:
    labels.delete_annotation(db, annotation_id)


@router.post("/annotations/{annotation_id}/split")
def split_annotation(db: Db, annotation_id: UUID, body: SplitAt) -> list[Annotation]:
    return labels.split_annotation(db, annotation_id, body.at_s)


@router.post("/annotations/merge")
def merge_annotations(db: Db, body: MergeIds) -> Annotation:
    return labels.merge_annotations(db, body.ids)


@router.post("/annotations/bulk")
def bulk_annotations(db: Db, body: BulkRequest) -> BulkResult:
    return labels.bulk(db, body)


@router.get("/annotations/search")
def search_annotations(
    db: Db,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    layer: Layer | None = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[ReviewItem]:
    return labels.search(db, q, layer=layer, cursor=cursor, limit=limit)


@router.get("/review")
def review_queue(
    db: Db,
    layer: Layer | None = None,
    max_confidence: Annotated[float, Query(ge=0, le=1)] = 0.6,
    cursor: str | None = None,
    limit: Limit = 50,
) -> Page[ReviewItem]:
    return labels.review(db, layer=layer, max_confidence=max_confidence, cursor=cursor, limit=limit)


@router.get("/label-classes")
def list_label_classes(db: Db) -> list[LabelClass]:
    return label_classes.list_classes(db)


@router.post("/label-classes", status_code=status.HTTP_201_CREATED)
def create_label_class(db: Db, body: LabelClassCreate) -> LabelClass:
    return label_classes.create_class(db, body)


@router.patch("/label-classes/{class_id}")
def update_label_class(db: Db, class_id: UUID, body: LabelClassUpdate) -> LabelClass:
    return label_classes.update_class(db, class_id, body)


@router.delete("/label-classes/{class_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_label_class(db: Db, class_id: UUID) -> None:
    label_classes.delete_class(db, class_id)
