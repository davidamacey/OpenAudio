"""The /v1 tool surface (A13): operations a chat tool can call, submissions, status and outputs.

Every submission is one `pipeline` job: get the audio in (upload or URL; skipped for a recording
already in the library), then run one operation. Its summary is plain sentences built from the
steps' results, so a chat model can relay it.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, BinaryIO, Literal, cast
from uuid import UUID

import anyio
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Conflict, Invalid, NotFound
from app.db.enums import AskEngine, JobKind, JobStatus, RecordingStatus, RequestedVia
from app.db.models import Job, Recording
from app.jobs import flow
from app.jobs.params import IngestParams, PipelineParams, UrlImportParams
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
from app.services import ask as ask_service
from app.services import ingest
from app.services.served import ServedFile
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


class TagParams(BaseModel):
    threshold: float = Field(default=0.3, ge=0, le=1, description="Lowest confidence to keep")


class LabelParams(BaseModel):
    language: str | None = None
    threshold: float = Field(default=0.3, ge=0, le=1)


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


class SyntheticParams(BaseModel):
    synthetic_threshold: float = Field(
        default=0.8, ge=0, le=1, description="Score at which a voice is called possibly synthetic"
    )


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


@dataclass(frozen=True)
class OpSpec:
    summary: str
    params: type[BaseModel]
    tasks: tuple[str, ...]  # model tasks that must have a model in the store
    build: Callable[[Session, BaseModel, int | None, Job], Job]
    # Why the operation cannot run with these params now (an engine that is off), or None.
    check: Callable[[Settings, BaseModel], str | None] | None = None


def _analyze(steps: list[AnalysisStep]) -> Callable[[Session, BaseModel, int | None, Job], Job]:
    def build(db: Session, params: BaseModel, rec: int | None, parent: Job) -> Job:
        values = params.model_dump()
        options = AnalyzeOptions(
            num_speakers=values.get("num_speakers"),
            min_speakers=values.get("min_speakers"),
            max_speakers=values.get("max_speakers"),
            language=values.get("language"),
            event_threshold=values.get("threshold", 0.3),
            synthetic_threshold=values.get("synthetic_threshold", 0.8),
        )
        return build_analyze_chain(db, rec, steps, options, via=VIA, parent=parent)

    return build


def _single(kind: JobKind) -> Callable[[Session, BaseModel, int | None, Job], Job]:
    def build(db: Session, params: BaseModel, rec: int | None, parent: Job) -> Job:
        if isinstance(params, ToolExport):
            params = ExportRequest.model_validate(params.model_dump())
        return flow.create(db, kind, params, via=VIA, recording_id=rec, parent=parent)

    return build


OPERATIONS: dict[str, OpSpec] = {
    "clean": OpSpec(
        "Remove background noise from speech (DPDFNet); optional loudness normalisation. Returns the cleaned audio.",
        CleanRequest,
        ("enhance",),
        _single(JobKind.enhance),
    ),
    "separate": OpSpec(
        "Pull one sound out of a mix by describing it, e.g. 'car horn' or 'man speaking' (SAM Audio). Returns the sound and the rest.",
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
    return None if ask_service.listen_key(settings) else "no audio-language model in the store"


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
        "Score speech quality (MOS 1 to 5) and production quality (1 to 10).",
        NoParams,
        ("vad", "quality"),
        _analyze(["quality"]),
    ),
    "languages": OpSpec(
        "Find which languages are spoken, and when.",
        NoParams,
        ("vad", "language"),
        _analyze(["language"]),
    ),
    "synthetic": OpSpec(
        "Hint whether each voice may be synthetic. Detectors are often wrong on new voices, phone "
        "audio and noisy recordings, so this is a hint, not proof.",
        SyntheticParams,
        ("diarization", "antispoof"),
        _analyze(["diarization", "synthetic"]),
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


def _missing_tasks(settings: Settings, tasks: tuple[str, ...]) -> list[str]:
    missing = []
    for task in tasks:
        if not any(spec.present(settings) for spec in catalog.SPECS if spec.task.value == task):
            missing.append(task)
    return missing


def operations(settings: Settings) -> Operations:
    ops = []
    for op_id, spec in OPERATIONS.items():
        missing = _missing_tasks(settings, spec.tasks)
        reason = f"no model in the store for: {', '.join(missing)}" if missing else None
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
    settings: Settings, operation: str, params: dict[str, Any], wait_s: float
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
    missing = _missing_tasks(settings, spec.tasks)
    if missing:
        raise Conflict(f"no model in the store for: {', '.join(missing)}", code="not_ready")
    reason = spec.check(settings, model) if spec.check is not None else None
    if reason is not None:
        raise Conflict(reason, code="not_ready")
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
    spec, params = _validate(settings, body.operation, body.params, body.wait_s)
    if body.recording_id is not None:
        rec = rec_repo.by_public_id(db, body.recording_id)
        if rec is None:
            raise NotFound("recording not found")
        if rec.status != RecordingStatus.ready:
            raise Conflict(f"the recording is {rec.status.value}", code="not_ready")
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
    spec, params = _validate(settings, body.operation, body.params, body.wait_s)
    staged, sha, size = ingest.stage_upload(
        fileobj, settings.scratch_dir, settings.max_upload_bytes
    )
    existing = rec_repo.original_by_sha(db, sha)
    if existing is not None and existing.status == RecordingStatus.ready:
        staged.unlink(missing_ok=True)
        parent = _pipeline(db, body.operation, params, existing.id)
    else:
        if existing is not None:
            staged.unlink(missing_ok=True)
            rec: Recording = existing
        else:
            rec = ingest.create_original(db, store, staged, sha, size, filename or "upload", None)
        parent = _pipeline(db, body.operation, params, rec.id)
        flow.create(
            db,
            JobKind.ingest,
            IngestParams(analyze=False),
            via=VIA,
            recording_id=rec.id,
            parent=parent,
        )
    spec.build(db, params, parent.recording_id, parent)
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
    deadline = time.monotonic() + min(wait_s, settings.tool_max_wait_s)

    def poll() -> ToolJob:
        db.rollback()  # end the snapshot so this read sees the workers' commits
        return status(db, settings, job_id)

    while time.monotonic() < deadline:
        await anyio.sleep(POLL_S)
        current = await anyio.to_thread.run_sync(poll)
        if current.status in ("succeeded", "failed", "cancelled"):
            return current
    return None


def output_file(db: Session, store: Storage, output_id: UUID) -> ServedFile:
    out = jobs_repo.output_by_public_id(db, output_id)
    if out is None or out.storage_key is None or not store.exists(out.storage_key):
        raise NotFound("output not found")
    return ServedFile(store.local_path(out.storage_key), out.media_type, out.name)


def status_feed(settings: Settings) -> StatusFeed:
    """Load state of every model, in open_speakers' /v1/status shape (kind audio-processing)."""
    states = catalog.read_states(settings)
    gpu = catalog.read_gpu(settings)
    names = {"idle": "stopped", "loaded": "ready"}
    models = []
    for spec in catalog.SPECS:
        published = states.get(spec.key, {})
        present = spec.present(settings)
        raw_state = str(published.get("state", "idle"))
        since = published.get("since")
        models.append(
            FeedModel(
                id=spec.key,
                name=spec.key.split("/")[-1],
                state=cast(FeedState, names.get(raw_state, raw_state)),
                gpu=settings.gpu_device_id if spec.device == "gpu" else None,
                vram_mb=round(spec.vram_gb * 1024),
                expected_load_s=spec.load_s,
                since=int(since) if isinstance(since, int | float) else None,
                busy=bool(published.get("busy", False)),
                available=present,
                reason=None if present else "not in the model store",
                capabilities=list(spec.capabilities),
                best_for=spec.best_for,
            )
        )
    pools = [
        FeedPool(
            name=f"gpu{settings.gpu_device_id}",
            gpu=settings.gpu_device_id,
            limit_mb=gpu.get("limit_mb"),
            used_mb=gpu.get("used_mb"),
        )
    ]
    return StatusFeed(updated_at=int(time.time()), pools=pools, models=models)
