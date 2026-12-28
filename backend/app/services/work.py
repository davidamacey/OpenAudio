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
from app.repositories import jobs as jobs_repo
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
from app.services import analysis_defaults, engine_steps, sound_tools, views, voiceprints
from app.services import ask as ask_service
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
    parent: Job | None = None,
) -> Job:
    """One analyze chain (see `build_analyze_chains`)."""
    return build_analyze_chains(db, [recording_id], steps, options, via=via, parent=parent)[0]


def build_analyze_chains(
    db: Session,
    recording_ids: Sequence[int | None],
    steps: Sequence[AnalysisStep],
    options: AnalyzeOptions,
    *,
    via: RequestedVia,
    parent: Job | None = None,
) -> list[Job]:
    """Per recording, a parent `analyze` job and its children, in dependency order (who speaks before
    what reads the turns): one bulk insert for the chains and one for their steps. The steps of the audio
    engine (`engine_steps.on_engine`), speakers and transcript among them, are one child together, which
    reads the recording once and says of each step it cannot do why; every other step is a child of its
    own. Nothing is sent until `flow.start_children` and a commit. Transcription with no language given
    gets language identification too when something may tell it: the engine transcribes a file in one
    language, and the language of each stretch says where that may be wrong. Captions that nothing can hear
    are a skipped child that says why; asked for alone, they are refused."""
    on_engine = engine_steps.on_engine()
    detect = "transcription" in steps and options.language is None and _can_detect(db, on_engine)
    ordered = ordered_steps(steps, detect_language=detect, on_engine=on_engine)
    alone = [s for s in ordered if engine_only(s) and not on_engine]
    if alone:
        raise Conflict(
            f"only the audio engine does {', '.join(alone)}, and none is set up",
            code="not_ready",
        )
    no_captions = ask_service.listen_off_reason(get_settings()) if "caption" in ordered else None
    if no_captions and ordered == ["caption"]:
        raise Conflict(no_captions, code="not_ready")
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
                skipped=no_captions if kind == JobKind.caption else None,
            )
            for chain in chains
            for kind, params in children
        ],
    )
    return chains


def _children(
    ordered: Sequence[AnalysisStep], options: AnalyzeOptions, on_engine: Collection[EngineStep]
) -> list[tuple[JobKind, BaseModel]]:
    """Kind and params of each child. The engine's comes right after the steps here that find the
    speech, whose turns it reads, and before all that read what it writes."""
    alone = StepParams(options=options)
    first = [s for s in ordered if s in ("vad", "diarization") and s not in on_engine]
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


def _can_detect(db: Session, on_engine: Collection[EngineStep]) -> bool:
    settings = get_settings()
    if on_engine:
        return settings.has_engine and "language" not in analysis_defaults.switched_off(db)
    return catalog.BY_KEY[catalog.LANGUAGE_KEY].present(settings)


def queue_steps(
    db: Session, recording_id: int, steps: Sequence[AnalysisStep], *, via: RequestedVia
) -> Job:
    """Queue analysis steps with default options."""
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


def _options(db: Session, asked: AnalyzeRequest) -> AnalyzeOptions:
    return asked.options or analysis_defaults.load(db).options


def analyze(db: Session, recording_id: UUID, body: AnalyzeRequest, *, via: RequestedVia) -> JobOut:
    rec = _ready(db, recording_id)
    chain = build_analyze_chain(db, rec.id, body.steps, _options(db, body), via=via)
    flow.start_children(db, chain)
    db.commit()
    return views.job(db, chain)


def clean(db: Session, recording_id: UUID, body: CleanRequest, *, via: RequestedVia) -> JobOut:
    engine_steps.require_sound(JobKind.enhance)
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
    engine_steps.require_sound(JobKind.separation)
    finder = engine_steps.span_finder()
    engine_steps.require_finder(body.find_spans, finder.off)
    rec = _ready(db, recording_id)
    _check_range(rec, body.start_s, body.end_s)
    sound_tools.check_search_length(body, rec.duration_s, finder)
    for span in body.sound_spans:
        _check_range(rec, span.start_s, span.end_s)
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
    asked = _operation_params(body.operation, body.params)
    engine_steps.require_sound(BATCH_KINDS[body.operation][0])
    if isinstance(asked, SeparateRequest):
        engine_steps.require_finder(asked.find_spans, engine_steps.span_finder().off)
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


def analyze_voiceprints_again(db: Session, *, via: RequestedVia) -> JobOut:
    """Queue the speakers of every recording whose voiceprints are of an older model. What of a person's
    stays, and how, is in `speech_write`. While such a batch is queued or runs, this answers with that one."""
    if not voiceprints.outdated(db).recordings_to_analyze:
        raise Conflict("no recording has voiceprints of an older model", code="nothing_to_do")
    params = BatchParams(
        operation="analyze", params={"steps": ["diarization"]}, recordings="old_voiceprints"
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
    the backfill command all start a batch here. Of the one over old voiceprints there is one at a time:
    it takes every recording there is to do, so a second would do them again."""
    if params.recordings == "old_voiceprints" and (
        running := jobs_repo.the_open_batch(db, params.recordings)
    ):
        return running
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
    if params.recordings == "old_voiceprints":
        return voiceprints.recordings_to_analyze(db)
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


def expand_batch(db: Session, job_id: int) -> None:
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
            _options(db, op_params),
            via=via,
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
