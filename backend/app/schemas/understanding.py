"""Measure, quality, search, matches, clip finding and questions (understanding plan 3.5)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.db.enums import AskEngine, JobStatus, MatchKind
from app.schemas.common import Ref, Wire
from app.schemas.jobs import Job

MAX_EXCERPT_S = 120.0
MAX_MEASURE_S = 30.0
MAX_CLIP_S = 60.0
MAX_SEARCH_LIMIT = 50
MAX_MATCHES = 500
MAX_QUESTION_CHARS = 2000


# ---- measure ------------------------------------------------------------------------------------


class Formants(BaseModel):
    f1: list[float | None]
    f2: list[float | None]
    f3: list[float | None]


class VoiceSummary(BaseModel):
    f0_median_hz: float | None = None
    f0_min_hz: float | None = None
    f0_max_hz: float | None = None
    f1_hz: float | None = None
    f2_hz: float | None = None
    f3_hz: float | None = None
    hnr_db: float | None = None
    jitter_pct: float | None = None
    shimmer_pct: float | None = None
    voiced_fraction: float


class Measure(BaseModel):
    """Pitch and formant tracks every `step_s` from `start_s` (null where there is no voice)."""

    start_s: float
    end_s: float
    step_s: float
    pitch_hz: list[float | None]
    formants_hz: Formants
    summary: VoiceSummary


# ---- quality ------------------------------------------------------------------------------------


class Aesthetics(BaseModel):
    """Four ratings of the sound by one model, about 1 to 10 each, as it gives them. They compare
    recordings and judge none."""

    pq: float | None = Field(default=None, description="Production quality")
    pc: float | None = Field(default=None, description="Production complexity")
    ce: float | None = Field(default=None, description="Content enjoyment")
    cu: float | None = Field(default=None, description="Content usefulness")
    model: str | None = Field(
        default=None, description="Null for ratings made before the audio engine did this"
    )
    revision: str | None = None
    licence: str | None = None
    licence_use: str | None = Field(
        default=None, description="What the licence allows, as the audio engine's code"
    )


class QualityWindow(BaseModel):
    start_s: float
    end_s: float
    speech_mos: float | None = None


class QualityScore(BaseModel):
    speech_mos: float | None = Field(default=None, description="Speech quality, 1 (bad) to 5")
    aesthetics: Aesthetics | None = None
    speech_s: float
    scorer: str | None = Field(
        default=None, description="The model of the speech score; null when speech was not scored"
    )
    scored_at: datetime
    windows: list[QualityWindow]


class QualityDelta(BaseModel):
    speech_mos: float | None = None
    aes_pq: float | None = None


class RecordingQuality(BaseModel):
    """This recording's scores and, for a derived recording, its parent's with the change."""

    current: QualityScore | None = None
    parent: QualityScore | None = None
    delta: QualityDelta | None = None
    sound_quality_reason: str | None = Field(
        default=None,
        description="Why the newest rating of the sound has no result, or a part of one: a sentence",
    )


# ---- search -------------------------------------------------------------------------------------


class SearchRecording(BaseModel):
    id: UUID
    name: str
    duration_s: float | None = None


class SearchRange(BaseModel):
    start_s: float
    end_s: float
    score: float


class SearchHit(BaseModel):
    recording: SearchRecording
    score: float
    ranges: list[SearchRange]


class SearchResults(BaseModel):
    items: list[SearchHit]


class SimilarRequest(Wire):
    recording_id: UUID
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    limit: int = Field(default=20, ge=1, le=MAX_SEARCH_LIMIT)

    @model_validator(mode="after")
    def _ordered(self) -> SimilarRequest:
        if self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        return self


class ToolSearchHit(SearchHit):
    url: str


class ToolSearchResults(BaseModel):
    items: list[ToolSearchHit]


# ---- matches and clips --------------------------------------------------------------------------


class RecordingMatch(BaseModel):
    other: Ref
    kind: MatchKind
    start_s: float
    end_s: float
    other_start_s: float
    other_end_s: float
    score: float


class RecordingMatches(BaseModel):
    items: list[RecordingMatch]
    omitted: int = Field(description="Matches past `limit`, which are not in `items`.")


class ClipRange(Wire):
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)

    @model_validator(mode="after")
    def _bounded(self) -> ClipRange:
        if self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        if self.end_s - self.start_s > MAX_CLIP_S:
            raise ValueError(f"a clip is at most {MAX_CLIP_S:.0f} s")
        return self


class FindClipParams(Wire):
    """`find_clip` job: a range of the job's recording, or an uploaded clip (`upload_key`)."""

    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    upload_key: str | None = None


# ---- questions ----------------------------------------------------------------------------------


class AskRequest(Wire):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    engine: AskEngine = AskEngine.read
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _ordered(self) -> AskRequest:
        if self.start_s is not None and self.end_s is not None and self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        return self


class AskParams(Wire):
    """`ask_audio` / `ask_text` job. `question_id` is the row the UI made; a /v1 ask has none and
    the job makes it once the recording exists."""

    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    start_s: float | None = Field(default=None, ge=0)
    end_s: float | None = Field(default=None, gt=0)
    question_id: UUID | None = None


class Question(BaseModel):
    id: UUID
    engine: AskEngine
    question: str
    answer: str | None = None
    label: str = Field(description="How the answer was made; show it beside the answer")
    start_s: float | None = None
    end_s: float | None = None
    status: JobStatus | None = None
    error: str | None = None
    job_id: UUID | None = None
    model_key: str | None = None
    created_at: datetime


class AskAccepted(BaseModel):
    question: Question
    job: Job


class AskEngineInfo(BaseModel):
    engine: AskEngine
    ready: bool
    reason: str | None = None
    model_key: str | None = None
    max_audio_s: float | None = Field(
        default=None, description="Most audio the engine hears in one question (listen only)"
    )
