"""Request dependencies: database session, settings, storage, the tool token and upload bounds."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import TooLarge, Unauthorized
from app.db.session import get_db
from app.storage.base import Storage
from app.storage.local import get_storage

Db = Annotated[Session, Depends(get_db)]
Config = Annotated[Settings, Depends(get_settings)]
Store = Annotated[Storage, Depends(get_storage)]


def require_token(settings: Config, authorization: Annotated[str | None, Header()] = None) -> None:
    """`/v1` needs `Authorization: Bearer <API_TOKEN>` when API_TOKEN is set."""
    if not settings.api_token:
        return
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(
        token.encode(), settings.api_token.encode()
    ):
        raise Unauthorized("a valid bearer token is required")


def bounded_upload(request: Request, settings: Config) -> None:
    """Refuse a body larger than MAX_UPLOAD_MB before it is read (the copy also counts bytes)."""
    length = request.headers.get("content-length")
    if length is not None and length.isdigit() and int(length) > settings.max_upload_bytes:
        raise TooLarge(f"upload is larger than {settings.max_upload_mb} MB")
