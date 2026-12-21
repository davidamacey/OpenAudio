"""Upload and URL import: stream to scratch, hash, dedupe, queue the ingest job."""

from __future__ import annotations

from typing import BinaryIO
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.enums import RequestedVia
from app.schemas.recordings import IngestAccepted, UrlImport
from app.storage.base import Storage


def accept_upload(
    db: Session,
    store: Storage,
    settings: Settings,
    fileobj: BinaryIO,
    filename: str,
    *,
    collection_id: UUID | None,
    analyze: bool | None,
    via: RequestedVia,
) -> IngestAccepted:
    raise NotImplementedError


def accept_url(
    db: Session, settings: Settings, body: UrlImport, *, via: RequestedVia
) -> IngestAccepted:
    raise NotImplementedError
