"""Work requests on recordings: each validates and queues one job, a step chain or a batch."""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, Invalid, NotFound
from app.db.enums import JobKind, RecordingStatus, RequestedVia
from app.db.models import Job, Recording
from app.jobs import flow
from app.jobs.params import STEP_KINDS, AnalyzeParams, BatchParams, StepParams, ordered_steps
from app.ml import catalog
from app.repositories import recordings as rec_repo
from app.schemas.jobs import Job as JobOut
from app.schemas.recordings import (
    AnalysisStep,
    AnalyzeOptions,
    AnalyzeRequest,
    BatchRequest,
    CleanRequest,
    RedactRequest,
    SeparateRequest,
    SplitRequest,
    TrimRequest,
)
from app.services import views
from app.services.recordings import get_row, require_ready

BATCH_KINDS: dict[str, tuple[JobKind, type[BaseModel]]] = {
    "analyze": (JobKind.analyze, AnalyzeRequest),
    "clean": (JobKind.enhance, CleanRequest),
    "separate": (JobKind.separation, SeparateRequest),
    "trim": (JobKind.trim, TrimRequest),
    "split": (JobKind.split_, SplitRequest),
}


def build_analyze_chain(
    db: Session,
    recording_id: int | None,
    steps: Sequence[AnalysisStep],
    options: AnalyzeOptions,
    *,
    via: RequestedVia,
    parent: Job | None = None,
) -> Job:
    """A parent `analyze` job and one child per step, in dependency order (diarization before the
    steps that read its turns). Nothing is sent until `flow.start_children` and a commit.
    Transcription with no language given is preceded by language identification when its model is
    in the store, so each stretch goes to the transcriber that knows its language."""
    ordered = ordered_steps(steps, detect_language=options.language is None and _can_detect())
    chain = flow.create(
        db,
        JobKind.analyze,
        AnalyzeParams(steps=ordered, options=options),
        via=via,
        recording_id=recording_id,
        parent=parent,
    )
    for step in ordered:
        flow.create(
            db,
            STEP_KINDS[step],
            StepParams(options=options),
            via=via,
            recording_id=recording_id,
            parent=chain,
        )
    return chain


def _can_detect() -> bool:
    settings = get_settings()
    return settings.transcription_provider == "local" and catalog.BY_KEY[
        catalog.LANGUAGE_KEY
    ].present(settings)


def queue_steps(
    db: Session, recording_id: int, steps: Sequence[AnalysisStep], *, via: RequestedVia
) -> Job:
    """Queue analysis steps with default options (follow-ups such as fingerprint and quality)."""
    chain = build_analyze_chain(db, recording_id, steps, AnalyzeOptions(), via=via)
    flow.start_children(db, chain)
    return chain


def _single(
    db: Session, rec: Recording, kind: JobKind, params: BaseModel, via: RequestedVia
) -> JobOut:
    job = flow.create(db, kind, params, via=via, recording_id=rec.id)
    flow.enqueue(db, job)
    db.commit()
    return views.job(db, job)


def _ready(db: Session, recording_id: UUID) -> Recording:
    return require_ready(get_row(db, recording_id))


def analyze(db: Session, recording_id: UUID, body: AnalyzeRequest, *, via: RequestedVia) -> JobOut:
    rec = _ready(db, recording_id)
    chain = build_analyze_chain(db, rec.id, body.steps, body.options, via=via)
    flow.start_children(db, chain)
    db.commit()
    return views.job(db, chain)


def clean(db: Session, recording_id: UUID, body: CleanRequest, *, via: RequestedVia) -> JobOut:
    return _single(db, _ready(db, recording_id), JobKind.enhance, body, via)


def _check_range(rec: Recording, start_s: float | None, end_s: float | None) -> None:
    duration = rec.duration_s or 0.0
    if start_s is not None and start_s >= duration:
        raise Invalid(f"start_s is past the end of the recording ({duration:.2f} s)")
    if end_s is not None and end_s > duration + 0.05:
        raise Invalid(f"end_s is past the end of the recording ({duration:.2f} s)")


def separate(
    db: Session, recording_id: UUID, body: SeparateRequest, *, via: RequestedVia
) -> JobOut:
    rec = _ready(db, recording_id)
    _check_range(rec, body.start_s, body.end_s)
    return _single(db, rec, JobKind.separation, body, via)


def trim(db: Session, recording_id: UUID, body: TrimRequest, *, via: RequestedVia) -> JobOut:
    return _single(db, _ready(db, recording_id), JobKind.trim, body, via)


def split(db: Session, recording_id: UUID, body: SplitRequest, *, via: RequestedVia) -> JobOut:
    return _single(db, _ready(db, recording_id), JobKind.split_, body, via)


def redact(db: Session, recording_id: UUID, body: RedactRequest, *, via: RequestedVia) -> JobOut:
    rec = _ready(db, recording_id)
    for r in body.ranges:
        _check_range(rec, r.start_s, r.end_s)
    return _single(db, rec, JobKind.redact, body, via)


def batch(db: Session, body: BatchRequest, *, via: RequestedVia) -> JobOut:
    kind, model = BATCH_KINDS[body.operation]
    try:
        op_params = model.model_validate(body.params)
    except ValidationError as exc:
        raise Invalid(f"params for {body.operation}: {exc.errors()[0]['msg']}") from exc
    ids = rec_repo.ids_for_public(db, body.recording_ids)
    missing = [str(p) for p in body.recording_ids if p not in ids]
    if missing:
        raise NotFound(f"recordings not found: {', '.join(missing[:5])}")
    rows = rec_repo.by_ids(db, list(dict.fromkeys(ids[p] for p in body.recording_ids)))
    not_ready = [r.name for r in rows if r.status != RecordingStatus.ready]
    if not_ready:
        raise Conflict(f"not ready yet: {', '.join(not_ready[:5])}", code="not_ready")
    parent = flow.create(
        db, JobKind.batch, BatchParams(operation=body.operation, params=body.params), via=via
    )
    for rec in rows:
        if isinstance(op_params, AnalyzeRequest):
            build_analyze_chain(
                db, rec.id, op_params.steps, op_params.options, via=via, parent=parent
            )
        else:
            flow.create(db, kind, op_params, via=via, recording_id=rec.id, parent=parent)
    flow.start_children(db, parent)
    db.commit()
    return views.job(db, parent)
