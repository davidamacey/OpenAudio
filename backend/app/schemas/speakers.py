"""Speakers of a recording and identities across recordings."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import Ref, Wire
from app.schemas.understanding import VoiceSummary


class VoiceStats(VoiceSummary):
    """A speaker's voice over `measured_s` of speech. `source`: who measured it, the audio engine or, before
    it did, Praat; their figures are close and not equal. `rules_version`: figures of the engine compare only
    within one."""

    measured_s: float | None = None
    pitch_spread_st: float | None = None
    loudness_db: float | None = None
    # Praat's were stored without it.
    source: Literal["engine", "praat"] = "praat"
    rules_version: str | None = None


class Speaker(BaseModel):
    id: UUID
    recording_id: UUID
    local_label: str
    display_name: str | None = None
    identity: Ref | None = None
    speech_s: float
    segment_count: int
    has_embedding: bool
    voice_stats: VoiceStats | None = None


class SpeakerUpdate(Wire):
    """Fields left out are unchanged; `identity_id: null` unlinks the identity."""

    display_name: str | None = Field(default=None, max_length=200)
    identity_id: UUID | None = None


class SpeakerMerge(Wire):
    source_ids: list[UUID] = Field(min_length=1, max_length=50)
    target_id: UUID


class IdentityMatch(BaseModel):
    identity: Ref
    similarity: float


class SpeakerMatch(BaseModel):
    speaker: Speaker
    recording: Ref
    similarity: float


class Matches(BaseModel):
    identities: list[IdentityMatch]
    speakers: list[SpeakerMatch]


class Voiceprints(BaseModel):
    """`recordings_to_analyze`: how many recordings have voiceprints of an older model, which are only
    compared with each other."""

    recordings_to_analyze: int


class Identity(BaseModel):
    id: UUID
    name: str
    notes: str | None = None
    verified: bool
    appearance_count: int
    created_at: datetime


class IdentityCreate(Wire):
    name: str = Field(min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    speaker_ids: list[UUID] = Field(default_factory=list, max_length=500)


class IdentityUpdate(Wire):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    verified: bool | None = None


class IdentityMerge(Wire):
    source_ids: list[UUID] = Field(min_length=1, max_length=50)


class Appearance(BaseModel):
    speaker: Speaker
    recording: Ref
