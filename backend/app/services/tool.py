"""The /v1 tool surface (A13): operations a chat tool can call, submissions, status and outputs.

Every submission is one `pipeline` job: get the audio in (upload or URL; skipped for a recording
already in the library), then run one operation. Its summary is plain sentences built from the
steps' results, so a chat model can relay it.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from itertools import chain
from typing import Annotated, Any, BinaryIO, Literal, cast
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Conflict, Invalid, NotFound
from app.db.enums import AskEngine, JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job
from app.engine.capability import SOUND, SPAN_FINDER, SlotOff
from app.engine.reasons import NOT_DEPLOYED, SWITCHED_OFF, off_in_words
from app.jobs import flow
from app.jobs.params import ENGINE_ONLY, PipelineParams, UrlImportParams
from app.ml import catalog
from app.repositories import jobs as jobs_repo
from app.repositories import recordings as rec_repo
from app.schemas.exports import ExportRequest
from app.schemas.recordings import (
    AnalysisStep,
    AnalyzeOptions,
    CleanRequest,
    RedactRequest,
    SeparateRequest,
    SplitRequest,
    TrimRequest,
)
from app.schemas.tool import (
    FeedModel,
    FeedPool,
    FeedState,
    Operation,
    OperationId,
    Operations,
    StatusFeed,
    ToolJob,
    ToolJobAccepted,
    ToolJobRequest,
    ToolOutput,
    ToolRecording,
    ToolStatus,
    ToolUpload,
)
from app.schemas.understanding import AskParams, FindClipParams
from app.services import analysis_defaults, engine_steps, ingest, sound_tools
from app.services import ask as ask_service
from app.services.polling import poll_until
from app.services.work import build_analyze_chain
from app.sound.fetch import FetchError, check_url
from app.storage.base import Storage

VIA = RequestedVia.tool
POLL_S = 1.0


class DiarizeParams(BaseModel):
    num_speakers: int | None = Field(default=None, ge=1, le=50)
    min_speakers: int | None = Field(default=None, ge=1, le=50)
    max_speakers: int | None = Field(default=None, ge=1, le=50)


class TranscribeParams(BaseModel):
    language: str | None = Field(default=None, description="ISO 639-1 code; omit to detect")


EventThreshold = Annotated[
    float | None,
    Field(
        ge=0, le=1, description="Lowest confidence to keep; omit for the measured one of each sound"
    ),
]


class TagParams(BaseModel):
    threshold: EventThreshold = None


class LabelParams(BaseModel):
    language: str | None = None
    threshold: EventThreshold = None


class EmotionParams(BaseModel):
    pass


class ToolExport(BaseModel):
    kind: Literal["labels", "audio", "speaker_clips", "voice_dataset"] = "labels"
    format: str = Field(
        default="srt",
        description="rttm, audacity, csv, json, srt, vtt, textgrid, wav, flac, mp3 or zip",
    )
    start_s: float | None = None
    end_s: float | None = None


class NoParams(BaseModel):
    pass


class ToolAsk(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    engine: AskEngine = Field(
        default=AskEngine.read,
        description="read: answers from the analysis, never hears the audio; listen: hears it",
    )
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)


class ToolFind(BaseModel):
    start_s: float | None = Field(default=None, ge=0, description="Default: the whole clip")
    end_s: float | None = Field(default=None, gt=0, description="At most 60 s after start_s")


EngineOff = Mapping[str, SlotOff]  # what would not be done now (`_engine_off`)
Builder = Callable[[Session, BaseModel, int | None, Job], Job]


@dataclass(frozen=True)
class OpSpec:
    summary: str
    params: type[BaseModel]
    tasks: tuple[str, ...]  # model tasks that must have a model in the store
    build: Builder
    # Why the operation cannot run with these params now (an engine that is off), or None.
    check: Callable[[Settings, BaseModel], str | None] | None = None


def _analyze(steps: list[AnalysisStep]) -> Builder:
    def build(db: Session, params: BaseModel, rec: int | None, parent: Job) -> Job:
        values = params.model_dump()
        options = AnalyzeOptions(
            num_speakers=values.get("num_speakers"),
            min_speakers=values.get("min_speakers"),
            max_speakers=values.get("max_speakers"),
            language=values.get("language"),
            event_threshold=values.get("threshold"),
        )
        return build_analyze_chain(db, rec, steps, options, via=VIA, parent=parent)

    return build


def _single(kind: JobKind) -> Builder:
    def build(db: Session, params: BaseModel, rec: int | None, parent: Job) -> Job:
        if isinstance(params, ToolExport):
            params = ExportRequest.model_validate(params.model_dump())
        return flow.create(db, kind, params, via=VIA, recording_id=rec, parent=parent)

    return build


OPERATIONS: dict[str, OpSpec] = {
    "clean": OpSpec(
        "Remove background noise from speech; optional loudness normalisation. Returns the cleaned audio.",
        CleanRequest,
        ("enhance",),
        _single(JobKind.enhance),
    ),
    "separate": OpSpec(
        "Pull one sound out of a mix by describing it in English, e.g. 'car horn' or 'man speaking'. Returns the sound and the rest.",
        SeparateRequest,
        ("separation",),
        _single(JobKind.separation),
    ),
    "diarize": OpSpec(
        "Find who spoke when, with a voice print per speaker.",
        DiarizeParams,
        ("diarization",),
        _analyze(["diarization"]),
    ),
    "transcribe": OpSpec(
        "Transcribe speech with word times, each word given to a speaker.",
        TranscribeParams,
        ("diarization", "transcription"),
        _analyze(["diarization", "transcription"]),
    ),
    "tag": OpSpec(
        "Tag sound events (AudioSet classes such as dog, siren, music, applause).",
        TagParams,
        ("events",),
        _analyze(["events"]),
    ),
    "emotion": OpSpec(
        "Label the emotion of each speaker turn.",
        EmotionParams,
        ("diarization", "emotion"),
        _analyze(["diarization", "emotion"]),
    ),
    "label": OpSpec(
        "Full labelling: speech regions, speakers, transcript and sound events in one go.",
        LabelParams,
        ("vad", "diarization", "transcription", "events"),
        _analyze(["vad", "diarization", "transcription", "events"]),
    ),
    "trim": OpSpec(
        "Cut leading and trailing silence and shorten long pauses. Returns the trimmed audio.",
        TrimRequest,
        ("vad",),
        _single(JobKind.trim),
    ),
    "split": OpSpec(
        "Split the audio into clips at pauses. Returns each clip.",
        SplitRequest,
        ("vad",),
        _single(JobKind.split_),
    ),
    "redact": OpSpec(
        "Mute or bleep given time ranges. Returns the redacted audio.",
        RedactRequest,
        (),
        _single(JobKind.redact),
    ),
    "export": OpSpec(
        "Export labels (SRT, VTT, RTTM, TextGrid, CSV, JSON, Audacity) or audio of the recording.",
        ToolExport,
        (),
        _single(JobKind.export),
    ),
}


def _ask(db: Session, params: BaseModel, rec: int | None, parent: Job) -> Job:
    assert isinstance(params, ToolAsk)
    return flow.create(
        db,
        ask_service.JOB_KINDS[params.engine],
        AskParams(question=params.question, start_s=params.start_s, end_s=params.end_s),
        via=VIA,
        recording_id=rec,
        parent=parent,
    )


def _ask_ready(settings: Settings, params: BaseModel) -> str | None:
    assert isinstance(params, ToolAsk)
    info = next(e for e in ask_service.engines(settings) if e.engine == params.engine)
    return None if info.ready else f"the {params.engine.value} engine is not ready: {info.reason}"


def _listen_ready(settings: Settings, _params: BaseModel) -> str | None:
    return ask_service.listen_off_reason(settings)


def _find(db: Session, params: BaseModel, rec: int | None, parent: Job) -> Job:
    assert isinstance(params, ToolFind)
    return flow.create(
        db,
        JobKind.find_clip,
        FindClipParams(start_s=params.start_s, end_s=params.end_s),
        via=VIA,
        recording_id=rec,
        parent=parent,
    )


OPERATIONS |= {
    "describe": OpSpec(
        "Describe the audio in a few sentences (an audio-language model hears it). Returns the "
        "caption in the summary.",
        NoParams,
        ("captioning",),
        _analyze(["caption"]),
        _listen_ready,
    ),
    "ask": OpSpec(
        "Answer a question about the audio. engine=read answers from the transcript, speakers, "
        "events and emotion without hearing it; engine=listen hears up to 10 minutes. The answer "
        "is in the summary.",
        ToolAsk,
        (),
        _ask,
        _ask_ready,
    ),
    "quality": OpSpec(
        "Score how clean speech sounds (MOS 1 to 5).",
        NoParams,
        ("vad", "quality"),
        _analyze(["quality"]),
    ),
    "sound_quality": OpSpec(
        "Rate any audio on enjoyment, usefulness, complexity and production quality, about 1 to 10 "
        "each. A model's impression, not a measurement.",
        NoParams,
        ("sound_quality",),
        _analyze(["sound_quality"]),
    ),
    "languages": OpSpec(
        "Find which languages are spoken, and when.",
        NoParams,
        ("vad", "language"),
        _analyze(["language"]),
    ),
    "voice": OpSpec(
        "Measure each speaker's voice: pitch, formants, HNR, jitter and shimmer.",
        NoParams,
        ("diarization", "voice"),
        _analyze(["diarization", "voice"]),
    ),
    "find": OpSpec(
        "Find where the submitted audio (a clip of at most 60 s) occurs in the library. Returns "
        "the matches in the summary and a JSON report.",
        ToolFind,
        ("fingerprint",),
        _find,
    ),
}

STATUS_MAP: dict[JobStatus, ToolStatus] = {
    JobStatus.queued: "queued",
    JobStatus.running: "running",
    JobStatus.cancelling: "running",
    JobStatus.succeeded: "succeeded",
    JobStatus.failed: "failed",
    JobStatus.skipped: "failed",
    JobStatus.cancelled: "cancelled",
}


def _tasks_off_reason(
    settings: Settings,
    tasks: tuple[str, ...],
    gpu: Mapping[str, int],
    engine: Mapping[str, str | None],
) -> str | None:
    """Why a task cannot run: no model in the store, or none that fits the GPU. One of the audio engine's
    (`_engine_tasks`) needs no model here and has a reason of its own."""
    for step, why in engine.items():
        if step in tasks and why is not None:
            return off_in_words(step, why)
    present = {
        task: [s for s in catalog.SPECS if s.task.value == task and s.present(settings)]
        for task in tasks
        if task not in engine
    }
    missing = [task for task, specs in present.items() if not specs]
    if missing:
        return f"no model in the store for: {', '.join(missing)}"
    for specs in present.values():
        reasons = [catalog.vram_shortfall(spec, gpu) for spec in specs]
        if all(reasons):
            return reasons[0]
    return None


def _engine_off() -> EngineOff:
    """Asked before the first query: no database connection waits for the engine."""
    off = dict(chain(engine_steps.why_off().items(), engine_steps.why_sound_off().items()))
    finder = engine_steps.span_finder()
    return off if finder.off is None else {**off, SPAN_FINDER: finder.off}


def _engine_tasks(db: Session, off: EngineOff) -> dict[str, str | None]:
    """The tasks that are the engine's, each with the code of why it would not be done now."""
    reasons = {step: found.reason for step, found in off.items()}
    reasons |= dict.fromkeys(analysis_defaults.switched_off(db), SWITCHED_OFF)
    on_engine = engine_steps.on_engine()
    alone = dict.fromkeys(ENGINE_ONLY - on_engine, NOT_DEPLOYED)
    return {task: reasons.get(task) for task in (*on_engine, *SOUND)} | alone


def operations(db: Session, settings: Settings) -> Operations:
    ops = []
    gpu = catalog.read_gpu(settings)
    engine = _engine_tasks(db, _engine_off())
    for op_id, spec in OPERATIONS.items():
        reason = _tasks_off_reason(settings, spec.tasks, gpu, engine)
        if reason is None and spec.check is not None:
            try:
                reason = spec.check(settings, spec.params.model_validate({}))
            except ValidationError:
                reason = None  # needs params to judge (ask); checked when submitted
        ops.append(
            Operation(
                id=cast(OperationId, op_id),
                summary=spec.summary,
                params=spec.params.model_json_schema(),
                ready=reason is None,
                reason=reason,
            )
        )
    return Operations(operations=ops)


def _validate(
    db: Session,
    settings: Settings,
    operation: str,
    params: dict[str, Any],
    wait_s: float,
    off: EngineOff,
) -> tuple[OpSpec, BaseModel]:
    spec = OPERATIONS.get(operation)
    if spec is None:
        raise NotFound(f"unknown operation {operation!r}", code="unknown_operation")
    if wait_s > settings.tool_max_wait_s:
        raise Invalid(f"wait_s may be at most {settings.tool_max_wait_s}", code="bad_params")
    try:
        model = spec.params.model_validate(params)
    except ValidationError as exc:
        err = exc.errors()[0]
        where = ".".join(str(p) for p in err.get("loc", ()))
        raise Invalid(
            f"params.{where}: {err['msg']}" if where else str(err["msg"]), code="bad_params"
        ) from exc
    engine = _engine_tasks(db, off)
    reason = _tasks_off_reason(settings, spec.tasks, catalog.read_gpu(settings), engine)
    if reason is None and spec.check is not None:
        reason = spec.check(settings, model)
    if reason is not None:
        raise Conflict(reason, code="not_ready")
    if isinstance(model, SeparateRequest):
        engine_steps.require_finder(model.find_spans, off.get(SPAN_FINDER))
    return spec, model


def _pipeline(db: Session, operation: str, params: BaseModel, recording_id: int | None) -> Job:
    return flow.create(
        db,
        JobKind.pipeline,
        PipelineParams(operation=operation, params=params.model_dump(mode="json")),
        via=VIA,
        recording_id=recording_id,
    )


def _accepted(job: Job) -> ToolJobAccepted:
    return ToolJobAccepted(job_id=job.public_id, status="queued", poll=f"/v1/jobs/{job.public_id}")


def submit(db: Session, settings: Settings, body: ToolJobRequest) -> ToolJobAccepted:
    off, finder = _engine_off(), engine_steps.span_finder()
    spec, params = _validate(db, settings, body.operation, body.params, body.wait_s, off)
    if body.recording_id is not None:
        rec = rec_repo.by_public_id(db, body.recording_id)
        if rec is None:
            raise NotFound("recording not found")
        if rec.status != RecordingStatus.ready:
            raise Conflict(f"the recording is {rec.status.value}", code="not_ready")
        if isinstance(params, SeparateRequest):
            sound_tools.check_search_length(params, rec.duration_s, finder)
        parent = _pipeline(db, body.operation, params, rec.id)
    else:
        url = str(body.source_url)
        try:
            check_url(url)
        except FetchError as exc:
            raise Invalid(str(exc), code="url_refused") from exc
        parent = _pipeline(db, body.operation, params, None)
        flow.create(db, JobKind.url_import, UrlImportParams(url=url), via=VIA, parent=parent)
    spec.build(db, params, parent.recording_id, parent)
    flow.start_children(db, parent)
    db.commit()
    return _accepted(parent)


def submit_upload(
    db: Session,
    store: Storage,
    settings: Settings,
    body: ToolUpload,
    fileobj: BinaryIO,
    filename: str | None,
) -> ToolJobAccepted:
    """The upload goes through the library's dedupe rule (`ingest.admit_upload`): a new or failed
    file is ingested as the pipeline's first step; a ready one is used as it is."""
    off = _engine_off()
    spec, params = _validate(db, settings, body.operation, body.params, body.wait_s, off)
    parent = _pipeline(db, body.operation, params, None)
    staged, sha, size = ingest.stage_upload(
        fileobj, settings.scratch_dir, settings.max_upload_bytes
    )
    admitted = ingest.admit_upload(
        db,
        store,
        staged,
        sha,
        size,
        filename or "upload",
        collection=None,
        analyze=False,
        via=VIA,
        parent=parent,
    )
    rec = admitted.require_ready()
    parent.recording_id = rec.id
    spec.build(db, params, rec.id, parent)
    flow.start_children(db, parent)
    db.commit()
    return _accepted(parent)


def _tool_job(db: Session, settings: Settings, job: Job) -> ToolJob:
    if job.kind != JobKind.pipeline:
        raise NotFound("not a tool job")
    params = PipelineParams.model_validate(job.params)
    outputs = [
        o
        for group in jobs_repo.outputs_of(db, jobs_repo.descendant_ids(db, job.id)).values()
        for o in group
    ]
    recording = None
    if job.recording_id is not None:
        rec = rec_repo.by_id(db, job.recording_id)
        if rec is not None:
            base = settings.public_base_url.rstrip("/")
            recording = ToolRecording(
                id=rec.public_id, name=rec.name, url=f"{base}/r/{rec.public_id}"
            )
    status = STATUS_MAP[job.status]
    summary = job.summary or (
        f"{params.operation} is {status} ({job.progress:.0%} done)."
        if status in ("queued", "running")
        else f"{params.operation} {status}."
    )
    return ToolJob(
        job_id=job.public_id,
        operation=cast(OperationId, params.operation),
        status=status,
        progress=round(job.progress, 3),
        summary=summary,
        recording=recording,
        outputs=[
            ToolOutput(
                id=o.public_id,
                name=o.name,
                kind=o.kind.value,
                format=o.format,
                media_type=o.media_type,
                bytes=o.size_bytes,
                url=f"/v1/outputs/{o.public_id}",
            )
            for o in outputs
        ],
        error=job.error,
    )


def status(db: Session, settings: Settings, job_id: UUID) -> ToolJob:
    job = jobs_repo.by_public_id(db, job_id)
    if job is None:
        raise NotFound("job not found")
    return _tool_job(db, settings, job)


async def wait_for(db: Session, settings: Settings, job_id: UUID, wait_s: float) -> ToolJob | None:
    """Poll the job without blocking the event loop; the finished body, or None at the deadline."""

    def poll() -> ToolJob | None:
        db.rollback()  # end the snapshot so this read sees the workers' commits
        current = status(db, settings, job_id)
        return current if current.status in ("succeeded", "failed", "cancelled") else None

    return await poll_until(
        poll, timeout_s=min(wait_s, settings.tool_max_wait_s), interval_s=POLL_S
    )


def status_feed(settings: Settings) -> StatusFeed:
    """Load state of every model, in open_speakers' /v1/status shape (kind audio-processing)."""
    states = catalog.read_states(settings)
    gpu = catalog.read_gpu(settings)
    names = {"idle": "stopped", "loaded": "ready"}
    models = []
    for spec in catalog.SPECS:
        published = states.get(spec.key, {})
        present = spec.present(settings)
        reason = catalog.vram_shortfall(spec, gpu) if present else "not in the model store"
        if present and spec.key in catalog.LISTEN_KEYS:
            reason = ask_service.listen_off_reason(settings)
        raw_state = str(published.get("state", "idle"))
        since = published.get("since")
        models.append(
            FeedModel(
                id=spec.key,
                name=spec.key.split("/")[-1],
                state=cast(FeedState, names.get(raw_state, raw_state)),
                gpu=settings.worker_card if spec.device == "gpu" else None,
                vram_mb=round(spec.vram_gb * 1024),
                expected_load_s=spec.load_s,
                since=int(since) if isinstance(since, int | float) else None,
                busy=bool(published.get("busy", False)),
                available=reason is None,
                reason=reason,
                capabilities=list(spec.capabilities),
                best_for=spec.best_for,
            )
        )
    pools = []
    if (card := settings.gpu_device_id) is not None:
        pools.append(
            FeedPool(
                name=f"gpu{card}",
                gpu=card,
                limit_mb=gpu.get("limit_mb"),
                used_mb=gpu.get("used_mb"),
            )
        )
    return StatusFeed(updated_at=int(time.time()), pools=pools, models=models)
