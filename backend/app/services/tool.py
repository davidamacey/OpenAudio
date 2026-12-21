"""The /v1 tool surface: operations, submissions, status and outputs."""

from __future__ import annotations

from typing import BinaryIO
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.schemas.tool import Operations, ToolJob, ToolJobAccepted, ToolJobRequest, ToolUpload
from app.services.served import ServedFile
from app.storage.base import Storage


def operations(db: Session) -> Operations:
    raise NotImplementedError


def submit(db: Session, settings: Settings, body: ToolJobRequest) -> ToolJobAccepted:
    raise NotImplementedError


def submit_upload(
    db: Session,
    store: Storage,
    settings: Settings,
    body: ToolUpload,
    fileobj: BinaryIO,
    filename: str | None,
) -> ToolJobAccepted:
    raise NotImplementedError


def status(db: Session, settings: Settings, job_id: UUID) -> ToolJob:
    raise NotImplementedError


def output_file(db: Session, store: Storage, output_id: UUID) -> ServedFile:
    raise NotImplementedError


async def wait_for(db: Session, settings: Settings, job_id: UUID, wait_s: float) -> ToolJob | None:
    raise NotImplementedError
