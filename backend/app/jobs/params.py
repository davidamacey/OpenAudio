"""The parameters each job kind stores in `jobs.params` (public ids only; validated on write and read).

Upload, `/analyze`, `/v1`, batches and retry all build jobs from these models, so a retry runs with
exactly the parameters of the original (BE H4).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.enums import JobKind
from app.schemas.collections import AlignRequest, ClusterRequest
from app.schemas.exports import ExportRequest
from app.schemas.recordings import (
    AnalysisStep,
    AnalyzeOptions,
    BatchOperation,
    CleanRequest,
    EngineStep,
    RedactRequest,
    SeparateRequest,
    SplitRequest,
    TrimRequest,
)
from app.schemas.understanding import AskParams, FindClipParams


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IngestParams(_Params):
    analyze: bool = False


class UrlImportParams(_Params):
    url: str
    collection_id: UUID | None = None
    analyze: bool = False


class AnalyzeParams(_Params):
    steps: list[AnalysisStep] = Field(min_length=1)
    options: AnalyzeOptions = Field(default_factory=AnalyzeOptions)


class StepParams(_Params):
    options: AnalyzeOptions = Field(default_factory=AnalyzeOptions)


class EngineParams(_Params):
    """Of a kind whose job waits for the audio engine. Having these params is what makes it one
    (`ENGINE_KINDS`). `first_try_at`: since when it has been waiting (`context.JobBusy`);
    `unreachable_since`: since when the engine has not answered it, null once it does; `waiting_for`: the
    last reason, for the user. A retry starts without them."""

    first_try_at: datetime | None = None
    unreachable_since: datetime | None = None
    waiting_for: str | None = None


class UnderstandParams(EngineParams):
    """The analysis steps one engine job does together."""

    steps: list[EngineStep] = Field(min_length=1)
    options: AnalyzeOptions = Field(default_factory=AnalyzeOptions)


class CleanParams(CleanRequest, EngineParams):
    """Noise removal, by one call to the engine."""


class SeparateParams(SeparateRequest, EngineParams):
    """A separation, by one call to the engine."""


class BatchParams(_Params):
    """A batch names its recordings; a worker creates its children (`work.expand_batch`).
    `recordings`: `listed` runs on `recording_ids`; `ready` and `ready_originals` (backfill) run on
    every ready recording, or every ready original, when the batch starts; `old_voiceprints` on those
    whose speakers must be analysed again to be compared with new ones."""

    operation: BatchOperation
    params: dict[str, Any] = Field(default_factory=dict)
    recording_ids: list[UUID] = Field(default_factory=list)
    recordings: Literal["listed", "ready", "ready_originals", "old_voiceprints"] = "listed"


class PipelineParams(_Params):
    """A tool submission: get the audio in (ingest or URL import), then run one operation."""

    operation: str
    params: dict[str, Any] = Field(default_factory=dict)


JOB_PARAMS: dict[JobKind, type[BaseModel]] = {
    JobKind.ingest: IngestParams,
    JobKind.url_import: UrlImportParams,
    JobKind.analyze: AnalyzeParams,
    JobKind.vad: StepParams,
    JobKind.diarization: StepParams,
    JobKind.events: StepParams,
    JobKind.emotion: StepParams,
    JobKind.transcription: StepParams,
    JobKind.features: StepParams,
    JobKind.enhance: CleanParams,
    JobKind.separation: SeparateParams,
    JobKind.export: ExportRequest,
    JobKind.cluster: ClusterRequest,
    JobKind.align: AlignRequest,
    JobKind.trim: TrimRequest,
    JobKind.split_: SplitRequest,
    JobKind.redact: RedactRequest,
    JobKind.batch: BatchParams,
    JobKind.pipeline: PipelineParams,
    JobKind.language: StepParams,
    JobKind.quality: StepParams,
    JobKind.embed: StepParams,
    JobKind.voice: StepParams,
    JobKind.caption: StepParams,
    JobKind.fingerprint: StepParams,
    JobKind.find_clip: FindClipParams,
    JobKind.ask_audio: AskParams,
    JobKind.ask_text: AskParams,
    JobKind.understand: UnderstandParams,
}

# Parents only coordinate their children; they have no Celery task.
PARENT_KINDS = frozenset({JobKind.analyze, JobKind.batch, JobKind.pipeline})
# Jobs that only wait for the audio engine, on a queue of their own: they need neither this app's GPU nor
# a processor. Only these can be put back in the queue, which needs `first_try_at`.
ENGINE_KINDS = frozenset(k for k, model in JOB_PARAMS.items() if issubclass(model, EngineParams))
# Of these, the ones whose work is a job of the engine's own, by the same id: it goes on there without
# this side until it is cancelled, and its failure leaves the other steps of an analysis what they need.
# The others are one call, which ends with whoever made it.
ENGINE_JOB_KINDS = frozenset({JobKind.understand})
# Children of these run one after another; a batch runs its children side by side.
SEQUENTIAL_KINDS = frozenset({JobKind.analyze, JobKind.pipeline})
# Steps the engine can do, by the name of its slot. All that one recording needs go in one job, which
# reads the file once. In the order their results are written: who speaks, then what is said by whom.
ENGINE_STEPS: dict[EngineStep, str] = {
    "diarization": "diarization",
    "transcription": "transcription",
    "events": "events",
    "emotion": "affect",
    "language": "language",
    "voice": "delivery",
    "noise": "noise",
    "sound_quality": "quality",
}
# Those no model or tool of this app can do instead.
ENGINE_ONLY: frozenset[EngineStep] = frozenset({"voice", "noise", "sound_quality"})
STEP_KINDS: dict[str, JobKind] = {
    "vad": JobKind.vad,
    "diarization": JobKind.diarization,
    "events": JobKind.events,
    "emotion": JobKind.emotion,
    "transcription": JobKind.transcription,
    "features": JobKind.features,
    "language": JobKind.language,
    "quality": JobKind.quality,
    "embed": JobKind.embed,
    "voice": JobKind.voice,
    "caption": JobKind.caption,
    "fingerprint": JobKind.fingerprint,
    "noise": JobKind.understand,
    "sound_quality": JobKind.understand,
}
# Steps run in this order whatever order the request lists them in: emotion, voice and
# transcription read diarization's speaker turns (BE M3); transcription reads the languages; the
# caption reads everything before it.
STEP_ORDER: tuple[AnalysisStep, ...] = (
    "vad",
    "diarization",
    "language",
    "transcription",
    "emotion",
    "voice",
    "events",
    "noise",
    "sound_quality",
    "features",
    "quality",
    "embed",
    "fingerprint",
    "caption",
)
# Steps that must know where speech is, which only diarization or speech detection finds: scored per
# stretch of it, or (noise) measured outside it.
NEEDS_SPEECH: frozenset[AnalysisStep] = frozenset(
    {"emotion", "language", "voice", "quality", "noise"}
)


def ordered_steps(
    steps: Iterable[AnalysisStep],
    *,
    detect_language: bool = False,
    on_engine: Collection[EngineStep] = (),
) -> list[AnalysisStep]:
    """The requested steps in the order they must run, with what they depend on added.
    `detect_language`: transcription with no language given gets the language step too. A transcription
    by the engine tells the steps of the same job where speech is, and stores no speech for the others."""
    wanted: set[AnalysisStep] = set(steps)
    if detect_language and "transcription" in wanted:
        wanted.add("language")
    blind = wanted & NEEDS_SPEECH
    if "transcription" in wanted and "transcription" in on_engine:
        blind -= set(on_engine)
    if blind and not wanted & {"vad", "diarization"}:
        wanted.add("vad")
    return [s for s in STEP_ORDER if s in wanted]


def engine_only(step: AnalysisStep) -> bool:
    return step in ENGINE_ONLY


def validate(kind: JobKind, params: BaseModel | dict[str, Any]) -> dict[str, Any]:
    """Validate params for a kind and return the JSON form stored in `jobs.params`."""
    model = JOB_PARAMS[kind]
    data = params.model_dump(mode="json") if isinstance(params, BaseModel) else params
    return model.model_validate(data).model_dump(mode="json")
