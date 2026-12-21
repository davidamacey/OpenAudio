"""Exports: queue an export job; serve its output files."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.db.enums import RequestedVia
from app.schemas.exports import ExportRequest
from app.schemas.jobs import Job
from app.services.served import ServedFile
from app.storage.base import Storage


def create_export(db: Session, body: ExportRequest, *, via: RequestedVia) -> Job:
    raise NotImplementedError


def output_file(db: Session, store: Storage, output_id: UUID) -> ServedFile:
    raise NotImplementedError
