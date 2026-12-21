"""ASGI entry point: `uvicorn app.main:app`. Migrations run once at start under an advisory lock."""

from __future__ import annotations

import logging
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from app.api.app import create_app
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.migrate import upgrade_to_head

settings = get_settings()
configure_logging()
log = logging.getLogger("openaudio")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings.scratch_dir.mkdir(parents=True, exist_ok=True)
    # Multipart uploads spool here (same volume as media), never on the container's root disk.
    tempfile.tempdir = str(settings.scratch_dir)
    await run_in_threadpool(upgrade_to_head)
    log.info("OpenAudio API ready")
    yield


app = create_app(settings, lifespan=lifespan)
