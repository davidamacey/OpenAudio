"""Work requests on recordings: each validates and queues one job, a step chain or a batch."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import Conflict, Invalid, NotFound
from app.db.enums import JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job, Recording
from app.jobs import flow
from app.jobs.params import (
    ENGINE_STEPS,
    STEP_KINDS,
    AnalyzeParams,
    BatchParams,
    StepParams,
    UnderstandParams,
    engine_only,
    ordered_steps,
)
from app.ml import catalog
from app.repositories import recordings as rec_repo
from app.schemas.jobs import Job as JobOut
from app.schemas.recordings import (
    AnalysisStep,
    AnalyzeOptions,
    AnalyzeRequest,
    BatchRequest,
    CleanRequest,
    EngineStep,
    RedactRequest,
    SeparateRequest,
    SplitRequest,
    TrimRequest,
)
from app.services import analysis_defaults, engine_steps, views
from app.services.recordings import get_row, require_ready

READY_PAGE = 500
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
    offered: Collection[EngineStep],
    parent: Job | None = None,
) -> Job:
    """One analyze chain (see `build_analyze_chains`)."""
    return build_analyze_chains(
        db, [recording_id], steps, options, via=via, offered=offered, parent=parent
    )[0]


def build_analyze_chains(
    db: Session,
    recording_ids: Sequence[int | None],
    steps: Sequence[AnalysisStep],
    options: AnalyzeOptions,
    *,
    via: RequestedVia,
    offered: Collection[EngineStep],
    parent: Job | None = None,
) -> list[Job]:
    """Per recording, a parent `analyze` job and its children, in dependency order (diarization
    before the steps that read its turns): one bulk insert for the chains and one for their steps.
    The steps the audio engine does (`offered`, from `engine_steps.offered()` before the session's
    first query) are one child together, which reads the recording once; every other step is a
    child of its own. Nothing is sent until `flow.start_children` and a commit. Transcription with
    no language given is preceded by language identification when something here can tell it, so
    each stretch goes to the transcriber that knows its language."""
    on_engine = set(offered)
    if on_engine:
        on_engine -= set(analysis_defaults.load(db).engine_steps_off)
    detect = options.language is None and _can_detect(on_engine)
    ordered = ordered_steps(steps, detect_language=detect)
    alone = [s for s in ordered if engine_only(s) and s not in on_engine]
    if alone:
        raise Conflict(
            f"only the audio engine does {', '.join(alone)}, and it is not set up for it",
            code="not_ready",
        )
    chain_params = AnalyzeParams(steps=ordered, options=options)
    children = _children(ordered, options, on_engine)
    parent_id = parent.id if parent is not None else None
    chains = flow.create_many(
        db,
        [
            flow.new_row(
                JobKind.analyze, chain_params, via=via, recording_id=rec, parent_id=parent_id
            )
            for rec in recording_ids
        ],
    )
    flow.create_many(
        db,
        [
            flow.new_row(
                kind,
                params,
                via=via,
                recording_id=chain.recording_id,
                parent_id=chain.id,
            )
            for chain in chains
            for kind, params in children
        ],
    )
    return chains


def _children(
    ordered: Sequence[AnalysisStep], options: AnalyzeOptions, on_engine: Collection[EngineStep]
) -> list[tuple[JobKind, BaseModel]]:
    """Kind and params of each child. The engine's comes right after the steps that find the
    speech, whose turns it reads, and before all that read what it writes."""
    alone = StepParams(options=options)
    first = [s for s in ordered if s in ("vad", "diarization")]
    together = [s for s in ENGINE_STEPS if s in ordered and s in on_engine]
    rest = [s for s in ordered if s not in first and s not in together]
    engine: list[tuple[JobKind, BaseModel]] = []
    if together:
        engine = [(JobKind.understand, UnderstandParams(steps=together, options=options))]
    return [
        *((STEP_KINDS[s], alone) for s in first),
        *engine,
        *((STEP_KINDS[s], alone) for s in rest),
    ]


def _can_detect(on_engine: Collection[EngineStep]) -> bool:
    settings = get_settings()
    return settings.transcription_provider == "local" and (
        "language" in on_engine or catalog.BY_KEY[catalog.LANGUAGE_KEY].present(settings)
    )


def queue_steps(
    db: Session, recording_id: int, steps: Sequence[AnalysisStep], *, via: RequestedVia
) -> Job:
    """Queue analysis steps with default options, all of them here: the follow-ups (quality after
    an edit) are none of the engine's, and the caller's session is open."""
    chain = build_analyze_chain(
        db, recording_id, steps, AnalyzeOptions(), via=via, offered=engine_steps.NONE
    )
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
    offered = engine_steps.offered()
    rec = _ready(db, recording_id)
    chain = build_analyze_chain(db, rec.id, body.steps, body.options, via=via, offered=offered)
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
    """Check the request and queue the batch parent; a worker creates its children
    (`expand_batch`), so the request does a fixed amount of work whatever the number of recordings."""
    _operation_params(body.operation, body.params)
    ids = rec_repo.ids_for_public(db, body.recording_ids)
    missing = [str(p) for p in body.recording_ids if p not in ids]
    if missing:
        raise NotFound(f"recordings not found: {', '.join(missing[:5])}")
    rows = rec_repo.by_ids(db, list(dict.fromkeys(ids[p] for p in body.recording_ids)))
    not_ready = [r.name for r in rows if r.status != RecordingStatus.ready]
    if not_ready:
        raise Conflict(f"not ready yet: {', '.join(not_ready[:5])}", code="not_ready")
    params = BatchParams(
        operation=body.operation,
        params=body.params,
        recording_ids=list(dict.fromkeys(body.recording_ids)),
    )
    parent = queue_batch(db, params, via=via)
    db.commit()
    return views.job(db, parent)


def _operation_params(operation: str, params: dict[str, Any]) -> BaseModel:
    _kind, model = BATCH_KINDS[operation]
    try:
        return model.model_validate(params)
    except ValidationError as exc:
        raise Invalid(f"params for {operation}: {exc.errors()[0]['msg']}") from exc


def queue_batch(db: Session, params: BatchParams, *, via: RequestedVia) -> Job:
    """The batch parent and its fan-out task (sent at commit). The batch request, its retry and
    the backfill command all start a batch here."""
    parent = flow.create(db, JobKind.batch, params, via=via)
    flow.enqueue_fan_out(db, parent)
    return parent


def batch_recordings(db: Session, params: BatchParams) -> list[int]:
    """The ready recordings a batch runs on, in the order named (or in id order)."""
    if params.recordings == "listed":
        found = rec_repo.ids_for_public(db, params.recording_ids)
        ready = {
            r.id
            for r in rec_repo.by_ids(db, list(found.values()))
            if r.status == RecordingStatus.ready
        }
        return [found[p] for p in params.recording_ids if found.get(p) in ready]
    ids: list[int] = []
    after = 0
    while page := rec_repo.ready_page(
        db,
        after_id=after,
        limit=READY_PAGE,
        originals_only=params.recordings == "ready_originals",
    ):
        ids += [r.id for r in page]
        after = page[-1].id
    return ids


def expand_batch(db: Session, job_id: int, offered: Collection[EngineStep]) -> None:
    """The fan-out task: create a queued batch's children in bulk and start the first wave
    (BATCH_WAVE_SIZE); each finished child starts the next. A redelivery after it ran does nothing."""
    parent = flow.lock_lineage(db, job_id)
    if parent is None or parent.kind != JobKind.batch or parent.status != JobStatus.queued:
        return
    params = BatchParams.model_validate(parent.params)
    op_params = _operation_params(params.operation, params.params)
    rec_ids = batch_recordings(db, params)
    if not rec_ids:
        flow.finish(db, parent, JobStatus.failed, error="none of the recordings is ready any more")
        return
    via = parent.requested_via
    if isinstance(op_params, AnalyzeRequest):
        build_analyze_chains(
            db,
            rec_ids,
            op_params.steps,
            op_params.options,
            via=via,
            offered=offered,
            parent=parent,
        )
    else:
        kind = BATCH_KINDS[params.operation][0]
        flow.create_many(
            db,
            [
                flow.new_row(kind, op_params, via=via, recording_id=rec, parent_id=parent.id)
                for rec in rec_ids
            ],
        )
    flow.start_children(db, parent)
