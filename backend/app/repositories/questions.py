"""SQL for questions asked about a recording and their answers."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db.enums import AskEngine
from app.db.models import Job, ModelVersion, RecordingQuestion
from app.repositories.paging import cursor_row


def create(
    db: Session,
    *,
    recording_id: int,
    engine: AskEngine,
    question: str,
    start_s: float | None,
    end_s: float | None,
    job_id: int | None = None,
) -> RecordingQuestion:
    row = RecordingQuestion(
        recording_id=recording_id,
        engine=engine,
        question=question,
        start_s=start_s,
        end_s=end_s,
        job_id=job_id,
    )
    db.add(row)
    db.flush()
    return row


def by_public_id(
    db: Session, public_id: UUID, *, for_update: bool = False
) -> RecordingQuestion | None:
    """uq_recording_questions_public_id."""
    stmt = select(RecordingQuestion).where(RecordingQuestion.public_id == public_id)
    if for_update:
        stmt = stmt.with_for_update()
    return db.scalars(stmt).one_or_none()


def page(
    db: Session, recording_id: int, *, after: UUID | None, limit: int
) -> list[tuple[RecordingQuestion, Job | None, str | None]]:
    """ix_recording_questions_recording_created, newest first; with each question's job (primary
    key) and model key (primary key of model_versions)."""
    stmt = (
        select(RecordingQuestion, Job, ModelVersion.model_key)
        .outerjoin(Job, Job.id == RecordingQuestion.job_id)
        .outerjoin(ModelVersion, ModelVersion.id == RecordingQuestion.model_version_id)
        .where(RecordingQuestion.recording_id == recording_id)
    )
    if after is not None:
        created, qid = cursor_row(
            db, RecordingQuestion, after, RecordingQuestion.created_at, RecordingQuestion.id
        )
        stmt = stmt.where(
            or_(
                RecordingQuestion.created_at < created,
                and_(RecordingQuestion.created_at == created, RecordingQuestion.id < qid),
            )
        )
    stmt = stmt.order_by(RecordingQuestion.created_at.desc(), RecordingQuestion.id.desc()).limit(
        limit + 1
    )
    return [(q, j, k) for q, j, k in db.execute(stmt)]
