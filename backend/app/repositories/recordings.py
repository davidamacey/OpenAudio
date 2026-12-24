"""SQL for recordings and collection membership. Each query names the index it uses."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection as Some
from collections.abc import Sequence
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import Select, and_, delete, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.enums import Derivation, ModelTask, RecordingStatus, RunStatus
from app.db.models import (
    AnalysisRun,
    Collection,
    CollectionRecording,
    Job,
    ModelVersion,
    Recording,
)
from app.repositories.paging import cursor_row, escape_like


def by_public_id(db: Session, public_id: UUID, *, for_update: bool = False) -> Recording | None:
    """uq_recordings_public_id."""
    stmt = select(Recording).where(Recording.public_id == public_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).one_or_none()


def by_id(db: Session, recording_id: int) -> Recording | None:
    return db.get(Recording, recording_id)


def lock(db: Session, recording_id: int) -> Recording | None:
    """Primary key, row lock; the locked row replaces what the session held (populate_existing).
    Lock the recording's jobs first: jobs before recordings."""
    stmt = select(Recording).where(Recording.id == recording_id).with_for_update()
    return db.scalars(stmt.execution_options(populate_existing=True)).one_or_none()


def by_ids(db: Session, ids: Sequence[int]) -> list[Recording]:
    if not ids:
        return []
    return list(db.scalars(select(Recording).where(Recording.id.in_(ids))))


def ids_for_public(db: Session, public_ids: Sequence[UUID]) -> dict[UUID, int]:
    """uq_recordings_public_id, one query for the whole list."""
    if not public_ids:
        return {}
    rows = db.execute(
        select(Recording.public_id, Recording.id).where(Recording.public_id.in_(public_ids))
    )
    return dict(rows.all())


def original_by_sha(db: Session, sha256: str, *, for_update: bool = False) -> Recording | None:
    """uq_recordings_source_sha256_original (partial, parent_id IS NULL). Locked, the row read
    replaces what the session held, so a decision is made on the committed state."""
    stmt = select(Recording).where(Recording.source_sha256 == sha256, Recording.parent_id.is_(None))
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return db.scalars(stmt).one_or_none()


def list_page(
    db: Session,
    *,
    collection_id: int | None,
    status: RecordingStatus | None,
    derivation: Derivation | None,
    q: str | None,
    after: UUID | None,
    limit: int,
) -> list[Recording]:
    """ix_recordings_created_at_id for the order; ix_recordings_status, ix_recordings_name_trgm and
    ix_collection_recordings_recording_id (via the collection's primary key) for the filters."""
    stmt: Select[tuple[Recording]] = select(Recording)
    if collection_id is not None:
        stmt = stmt.join(
            CollectionRecording,
            and_(
                CollectionRecording.recording_id == Recording.id,
                CollectionRecording.collection_id == collection_id,
            ),
        )
    if status is not None:
        stmt = stmt.where(Recording.status == status)
    if derivation is not None:
        stmt = stmt.where(Recording.derivation == derivation)
    if q:
        stmt = stmt.where(Recording.name.ilike(f"%{escape_like(q)}%", escape="\\"))
    if after is not None:
        created, rid = cursor_row(db, Recording, after, Recording.created_at, Recording.id)
        stmt = stmt.where(
            or_(
                Recording.created_at < created,
                and_(Recording.created_at == created, Recording.id < rid),
            )
        )
    stmt = stmt.order_by(Recording.created_at.desc(), Recording.id.desc()).limit(limit + 1)
    return list(db.scalars(stmt))


def collection_public_ids(db: Session, recording_ids: Sequence[int]) -> dict[int, list[UUID]]:
    """ix_collection_recordings_recording_id; one query for a page."""
    out: dict[int, list[UUID]] = defaultdict(list)
    if not recording_ids:
        return out
    rows = db.execute(
        select(CollectionRecording.recording_id, Collection.public_id)
        .join(Collection, Collection.id == CollectionRecording.collection_id)
        .where(CollectionRecording.recording_id.in_(recording_ids))
        .order_by(CollectionRecording.added_at)
    )
    for rid, pub in rows:
        out[rid].append(pub)
    return out


def current_analyses(db: Session, recording_ids: Sequence[int]) -> dict[int, list[ModelTask]]:
    """uq_analysis_runs_current (partial on is_current); one query for a page."""
    out: dict[int, list[ModelTask]] = defaultdict(list)
    if not recording_ids:
        return out
    rows = db.execute(
        select(AnalysisRun.recording_id, AnalysisRun.kind)
        .where(
            AnalysisRun.recording_id.in_(recording_ids),
            AnalysisRun.is_current,
            AnalysisRun.status == RunStatus.succeeded,
        )
        .distinct()  # a recording may keep several searches
        .order_by(AnalysisRun.kind)
    )
    for rid, kind in rows:
        out[rid].append(kind)
    return out


class MakingRun(NamedTuple):
    """The run that made a recording, with its model."""

    kind: ModelTask
    params: dict[str, Any]
    job_id: UUID | None
    model: str
    revision: str
    licence: str | None
    licence_use: str | None


def making_runs(db: Session, run_ids: Some[int]) -> dict[int, MakingRun]:
    """pk_analysis_runs, pk_model_versions and pk_jobs, by `Recording.derived_by_run_id`; one query for a
    page. The job may be gone."""
    if not run_ids:
        return {}
    rows = db.execute(
        select(
            AnalysisRun.id,
            AnalysisRun.kind,
            AnalysisRun.params,
            Job.public_id,
            ModelVersion.model_key,
            ModelVersion.revision,
            ModelVersion.licence,
            ModelVersion.licence_use,
        )
        .join(ModelVersion, ModelVersion.id == AnalysisRun.model_version_id)
        .outerjoin(Job, Job.id == AnalysisRun.job_id)
        .where(AnalysisRun.id.in_(set(run_ids)))
    )
    return {
        r.id: MakingRun(
            r.kind, r.params, r.public_id, r.model_key, r.revision, r.licence, r.licence_use
        )
        for r in rows
    }


def parent_public_ids(db: Session, parent_ids: Sequence[int]) -> dict[int, UUID]:
    if not parent_ids:
        return {}
    rows = db.execute(select(Recording.id, Recording.public_id).where(Recording.id.in_(parent_ids)))
    return dict(rows.all())


def tree(db: Session, root_id: int) -> list[Recording]:
    """The root and every descendant (recursive CTE over ix_recordings_parent_id)."""
    base = select(Recording.id).where(Recording.id == root_id).cte("tree", recursive=True)
    base = base.union_all(select(Recording.id).where(Recording.parent_id == base.c.id))
    return list(
        db.scalars(
            select(Recording).where(Recording.id.in_(select(base.c.id))).order_by(Recording.id)
        )
    )


def families(
    db: Session, public_ids: Sequence[UUID], *, for_update: bool = True
) -> list[Recording]:
    """The named recordings and every descendant, locked for update unless told otherwise
    (uq_recordings_public_id, then a recursive CTE over ix_recordings_parent_id; UNION drops a
    child that was also named)."""
    if not public_ids:
        return []
    base = select(Recording.id).where(Recording.public_id.in_(public_ids)).cte(recursive=True)
    base = base.union(select(Recording.id).where(Recording.parent_id == base.c.id))
    stmt = select(Recording).where(Recording.id.in_(select(base.c.id))).order_by(Recording.id)
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    return list(db.scalars(stmt))


def delete_by_ids(db: Session, ids: Sequence[int]) -> None:
    """Primary key; one statement, the database cascades the rest."""
    if ids:
        db.execute(delete(Recording).where(Recording.id.in_(ids)))


def root_of(db: Session, recording: Recording) -> Recording:
    current = recording
    while current.parent_id is not None:
        parent = by_id(db, current.parent_id)
        if parent is None:
            break
        current = parent
    return current


def link_collection(db: Session, collection_id: int, recording_ids: Sequence[int]) -> int:
    """Primary key (collection_id, recording_id); existing links are kept."""
    if not recording_ids:
        return 0
    result = db.execute(
        insert(CollectionRecording)
        .values([{"collection_id": collection_id, "recording_id": r} for r in recording_ids])
        .on_conflict_do_nothing()
        .returning(literal(1))
    )
    return len(result.all())


def copy_collections(db: Session, from_recording: int, to_recording: int) -> None:
    """Put a recording in every collection of another. ix_collection_recordings_recording_id."""
    db.execute(
        insert(CollectionRecording).from_select(
            ["collection_id", "recording_id"],
            select(CollectionRecording.collection_id, literal(to_recording)).where(
                CollectionRecording.recording_id == from_recording
            ),
        )
    )


def unlink_collection(db: Session, collection_id: int, recording_ids: Sequence[int]) -> int:
    if not recording_ids:
        return 0
    result = db.execute(
        delete(CollectionRecording)
        .where(
            CollectionRecording.collection_id == collection_id,
            CollectionRecording.recording_id.in_(recording_ids),
        )
        .returning(literal(1))
    )
    return len(result.all())


def count_in_collections(db: Session, collection_ids: Sequence[int]) -> dict[int, int]:
    """Primary key prefix (collection_id)."""
    if not collection_ids:
        return {}
    rows = db.execute(
        select(CollectionRecording.collection_id, func.count())
        .where(CollectionRecording.collection_id.in_(collection_ids))
        .group_by(CollectionRecording.collection_id)
    )
    return dict(rows.all())


def in_collection(db: Session, collection_id: int) -> list[Recording]:
    return list(
        db.scalars(
            select(Recording)
            .join(CollectionRecording, CollectionRecording.recording_id == Recording.id)
            .where(CollectionRecording.collection_id == collection_id)
            .order_by(CollectionRecording.added_at, Recording.id)
        )
    )


def collection_ids_of(db: Session, recording_id: int) -> list[int]:
    """ix_collection_recordings_recording_id."""
    return list(
        db.scalars(
            select(CollectionRecording.collection_id).where(
                CollectionRecording.recording_id == recording_id
            )
        )
    )


def ready_page(
    db: Session, *, after_id: int, limit: int, originals_only: bool = False
) -> list[Recording]:
    """Ready recordings in id order (backfills walk them in pages); primary key and
    ix_recordings_status."""
    stmt = select(Recording).where(
        Recording.status == RecordingStatus.ready, Recording.id > after_id
    )
    if originals_only:
        stmt = stmt.where(Recording.parent_id.is_(None))
    return list(db.scalars(stmt.order_by(Recording.id).limit(limit)))
