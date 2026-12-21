"""Recordings: list, read, rename, delete with children and files, audio and peaks."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import Derivation, RecordingStatus
from app.schemas.common import Page
from app.schemas.recordings import IntegrityReport, Recording, RecordingUpdate
from app.services.served import ServedFile
from app.storage.base import Storage


def list_recordings(
    db: Session,
    *,
    collection: UUID | None,
    status: RecordingStatus | None,
    derivation: Derivation | None,
    q: str | None,
    cursor: str | None,
    limit: int,
) -> Page[Recording]:
    raise NotImplementedError


def get_recording(db: Session, recording_id: UUID) -> Recording:
    raise NotImplementedError


def update_recording(db: Session, recording_id: UUID, body: RecordingUpdate) -> Recording:
    raise NotImplementedError


def delete_recording(db: Session, store: Storage, recording_id: UUID) -> None:
    raise NotImplementedError


def audio_file(
    db: Session,
    store: Storage,
    recording_id: UUID,
    variant: Literal["canonical", "original"],
) -> ServedFile:
    raise NotImplementedError


def peaks_file(db: Session, store: Storage, recording_id: UUID) -> ServedFile:
    raise NotImplementedError


def versions(db: Session, recording_id: UUID) -> list[Recording]:
    raise NotImplementedError


def verify_original(db: Session, store: Storage, recording_id: UUID) -> IntegrityReport:
    raise NotImplementedError
