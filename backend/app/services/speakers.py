"""Speakers of a recording: rename, link, merge, match by voice."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.speakers import Matches, Speaker, SpeakerMerge, SpeakerUpdate


def list_speakers(db: Session, recording_id: UUID) -> list[Speaker]:
    raise NotImplementedError


def update_speaker(db: Session, speaker_id: UUID, body: SpeakerUpdate) -> Speaker:
    raise NotImplementedError


def merge_speakers(db: Session, body: SpeakerMerge) -> Speaker:
    raise NotImplementedError


def matches(db: Session, speaker_id: UUID, *, limit: int) -> Matches:
    raise NotImplementedError
