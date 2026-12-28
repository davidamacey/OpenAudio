"""Recordings and the work requests that act on one (analyze, clean, separate, trim, split, redact)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    Field,
    StringConstraints,
    WithJsonSchema,
    model_validator,
)

from app.db.enums import Derivation, ModelTask, Origin, RecordingStatus
from app.schemas.common import Wire
from app.schemas.jobs import Job

AnalysisStep = Literal[
    "vad",
    "diarization",
    "events",
    "emotion",
    "transcription",
    "features",
    "language",
    "quality",
    "embed",
    "voice",
    "caption",
    "fingerprint",
    "noise",
    "sound_quality",
]
# Those the audio engine can do (`jobs.params.ENGINE_STEPS`).
EngineStep = Literal[
    "diarization",
    "transcription",
    "events",
    "emotion",
    "language",
    "voice",
    "noise",
    "sound_quality",
]
ANALYSIS_STEPS: tuple[AnalysisStep, ...] = (
    "vad",
    "diarization",
    "events",
    "emotion",
    "transcription",
    "features",
    "language",
    "quality",
    "embed",
    "voice",
    "caption",
    "fingerprint",
    "noise",
    "sound_quality",
)


Preset = Literal["fast", "balanced", "best"]
FindSpans = Literal["auto", "on", "off"]


class TimeRange(Wire):
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> TimeRange:
        if self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        return self


class Separated(BaseModel):
    """What a separation was asked for, with the preset and the seed that ran."""

    prompt: str
    start_s: float | None = None
    end_s: float | None = None
    sound_spans: list[TimeRange]
    find_spans: FindSpans
    preset: Preset | None = None
    keep_residual: bool
    seed: str | None = Field(
        default=None, description="Digits: a number in a browser is exact only up to 2^53"
    )
    watermark: str | None = Field(default=None, description="The code in the audio, if it has one")


class MadeBy(BaseModel):
    """The model that made a recording from another one."""

    job_id: UUID | None = Field(default=None, description="Shared by the results of one job")
    model: str
    revision: str
    licence: str | None = None
    licence_use: str | None = Field(
        default=None, description="What the licence allows, as the audio engine's code"
    )
    separated: Separated | None = None


class Recording(BaseModel):
    id: UUID
    parent_id: UUID | None = None
    derivation: Derivation
    name: str
    original_filename: str | None = None
    origin: Origin
    status: RecordingStatus
    error: str | None = None
    duration_s: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    size_bytes: int | None = None
    container: str | None = None
    codec: str | None = None
    collection_ids: list[UUID]
    analyses: list[ModelTask]
    duplicate_count: int = 0
    speech_mos: float | None = None
    made_by: MadeBy | None = None
    created_at: datetime
    updated_at: datetime


class IntegrityReport(BaseModel):
    """The original file hashed again and compared with the sha256 stored at ingest."""

    recording_id: UUID
    stored_sha256: str
    computed_sha256: str | None = None
    ok: bool
    detail: str


class IntegrityCheck(BaseModel):
    """A queued or finished integrity check. Poll it while `status` is `pending`; `report` is set
    when it is `done`, `error` when it `failed`. A result is kept for five minutes."""

    check_id: UUID
    recording_id: UUID
    status: Literal["pending", "done", "failed"]
    report: IntegrityReport | None = None
    error: str | None = None


class BulkDelete(BaseModel):
    """A queued delete of many recordings, one family (a recording and its versions) at a time.
    Poll it while `status` is `pending`. When it is `done`, `count` says how many of the named
    recordings were deleted, and `error` notes any left (new work kept starting on them, or the
    database refused them) and any deleted whose files stayed in the media store; when it
    `failed`, `error` says why. A result is kept for five minutes."""

    delete_id: UUID
    status: Literal["pending", "done", "failed"]
    count: int | None = None
    error: str | None = None


class RecordingUpdate(Wire):
    name: str = Field(min_length=1, max_length=500)


class IngestAccepted(BaseModel):
    recording: Recording | None = None
    job: Job


class UrlImport(Wire):
    url: AnyHttpUrl
    collection_id: UUID | None = None
    analyze: bool | None = None


class Peaks(BaseModel):
    """Waveform peaks for wavesurfer: one array per channel (mono here), values in 0..1."""

    duration_s: float
    peaks_per_second: float
    peaks: list[list[float]]


class AnalyzeOptions(Wire):
    """The speaker counts are for an install without the audio engine: the engine finds the number of
    speakers itself, and a job that was given one says that it was not used."""

    num_speakers: int | None = Field(default=None, ge=1, le=50)
    min_speakers: int | None = Field(default=None, ge=1, le=50)
    max_speakers: int | None = Field(default=None, ge=1, le=50)
    language: str | None = Field(default=None, min_length=2, max_length=8)
    event_threshold: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="One threshold for every sound event. Null: each sound has the one the audio engine "
        "measured for it; without the engine, 0.3",
    )
    vad_threshold: float = Field(default=0.5, ge=0.05, le=0.95)


class AnalyzeRequest(Wire):
    steps: list[AnalysisStep] = Field(min_length=1)
    options: AnalyzeOptions | None = Field(default=None, description="Null: the saved defaults")


class CleanRequest(Wire):
    strength: float = Field(default=1.0, ge=0.0, le=1.0)
    normalize_lufs: float | None = Field(default=None, ge=-40.0, le=-5.0)
    score_quality: bool = Field(
        default=True,
        description="Score speech quality of the cleaned audio (and the original), and rate the sound "
        "of both when `sound_quality` is one of the steps in the settings",
    )


# The model size a job, a batch or a caller named before the engine did this, as the preset nearest to it.
_PRESET_OF_SIZE = {"small": "fast", "base": "balanced"}

# A browser cannot write a number above 2^53 exactly, so digits are taken too.
_SEED: dict[str, Any] = {
    "anyOf": [{"type": "integer", "minimum": 0}, {"type": "string", "pattern": "^[0-9]{1,20}$"}]
}


class SeparateRequest(Wire):
    prompt: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ] = Field(description="The sound to pull out, in English, such as `a dog barking`")
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    sound_spans: list[TimeRange] = Field(
        default_factory=list, max_length=64, description="Where the sound is, when that is known"
    )
    find_spans: FindSpans = Field(
        default="auto",
        description="auto: the engine looks for the sound itself when it can and no places are given; "
        "on: it looks in any case, and adds what it finds to the places given; off: it does not look. "
        "It looks in at most four hours at once",
    )
    preset: Preset = "balanced"
    keep_residual: bool = True
    seed: Annotated[int, Field(ge=0, lt=2**64), WithJsonSchema(_SEED)] | None = Field(
        default=None,
        description="The same seed gives the same result again. A number, or its digits as text",
    )

    @model_validator(mode="before")
    @classmethod
    def _size_before(cls, data: Any) -> Any:
        size = data.get("size") if isinstance(data, dict) else None
        if not isinstance(size, str) or size not in _PRESET_OF_SIZE:
            return data
        rest = {key: value for key, value in data.items() if key != "size"}
        return {"preset": _PRESET_OF_SIZE[size], **rest}

    @model_validator(mode="after")
    def _range(self) -> SeparateRequest:
        if self.start_s is not None and self.end_s is not None and self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        return self


class SoundTool(BaseModel):
    """Whether the audio engine can do this now. When it cannot, `reason` is a sentence for the user."""

    ready: bool
    reason: str | None = None


class SeparationTool(SoundTool):
    find_spans: list[FindSpans] = Field(
        description="The values of `find_spans` that this engine serves; `on` only with a model for it"
    )
    find_spans_reason: str | None = Field(
        default=None,
        description="Why the engine does not look for the sound itself; empty when it does, and while it "
        "does not answer",
    )
    find_spans_max_s: float = Field(description="The longest part in which it looks for a sound")


class SoundTools(BaseModel):
    enhance: SoundTool
    separation: SeparationTool


class TrimRequest(Wire):
    """Remove leading and trailing silence and shorten long pauses, using speech regions (VAD)."""

    edges: bool = True
    max_pause_s: float | None = Field(default=1.0, ge=0.1, le=60.0)
    pad_s: float = Field(default=0.15, ge=0.0, le=2.0)


class SplitRequest(Wire):
    """Cut a recording into clips at pauses; each clip becomes an `excerpt` child."""

    min_pause_s: float = Field(default=0.6, ge=0.1, le=10.0)
    min_clip_s: float = Field(default=1.0, ge=0.2, le=600.0)
    max_clip_s: float = Field(default=30.0, ge=1.0, le=3600.0)
    pad_s: float = Field(default=0.1, ge=0.0, le=2.0)

    @model_validator(mode="after")
    def _bounds(self) -> SplitRequest:
        if self.max_clip_s < self.min_clip_s:
            raise ValueError("max_clip_s must be at least min_clip_s")
        return self


class RedactRequest(Wire):
    """Mute or bleep annotations and time ranges into a new `redacted` child recording."""

    annotation_ids: list[UUID] = Field(default_factory=list, max_length=5000)
    ranges: list[TimeRange] = Field(default_factory=list, max_length=5000)
    mode: Literal["mute", "bleep"] = "bleep"

    @model_validator(mode="after")
    def _something(self) -> RedactRequest:
        if not self.annotation_ids and not self.ranges:
            raise ValueError("give annotation_ids or ranges")
        return self


BatchOperation = Literal["analyze", "clean", "separate", "trim", "split"]


class BatchRequest(Wire):
    recording_ids: list[UUID] = Field(min_length=1, max_length=500)
    operation: BatchOperation
    params: dict[str, object] = Field(default_factory=dict)
