"""Recordings that share audio (duplicates, excerpts, overlaps) and finding a clip in the library."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import Invalid, TooLarge
from app.db.enums import JobKind, RequestedVia
from app.jobs import flow
from app.repositories import matches as repo
from app.repositories import speakers as speakers_repo
from app.schemas.common import Ref
from app.schemas.jobs import Job as JobOut
from app.schemas.understanding import (
    MAX_CLIP_S,
    ClipRange,
    FindClipParams,
    RecordingMatch,
    RecordingMatches,
)
from app.services import ingest, views
from app.services.recordings import get_row, require_ready
from app.sound import ffmpeg
from app.storage import base as keys
from app.storage.base import Storage

MAX_CLIP_BYTES = 64 * 1024 * 1024  # a minute of 48 kHz stereo 24-bit WAV is about 17 MB


def recording_matches(db: Session, recording_id: UUID, *, limit: int) -> RecordingMatches:
    rec = get_row(db, recording_id)
    rows, total = repo.of_recording(db, rec.id, limit=limit)
    refs = speakers_repo.recording_refs(db, [m.other_recording_id for m in rows])
    return RecordingMatches(
        items=[
            RecordingMatch(
                other=Ref(id=refs[m.other_recording_id][0], name=refs[m.other_recording_id][1]),
                kind=m.kind,
                start_s=m.start_s,
                end_s=m.end_s,
                other_start_s=m.other_start_s,
                other_end_s=m.other_end_s,
                score=m.score,
            )
            for m in rows
            if m.other_recording_id in refs
        ],
        omitted=total - len(rows),
    )


def find_range(db: Session, recording_id: UUID, body: ClipRange, *, via: RequestedVia) -> JobOut:
    """Where else a stretch of this recording occurs."""
    rec = require_ready(get_row(db, recording_id))
    if body.end_s > (rec.duration_s or 0.0) + 0.05:
        raise Invalid(f"end_s is past the end of the recording ({rec.duration_s or 0:.2f} s)")
    job = flow.create(
        db,
        JobKind.find_clip,
        FindClipParams(start_s=body.start_s, end_s=body.end_s),
        via=via,
        recording_id=rec.id,
    )
    flow.enqueue(db, job)
    db.commit()
    return views.job(db, job)


def find_upload(
    db: Session,
    store: Storage,
    settings: Settings,
    fileobj: BinaryIO,
    filename: str,
    *,
    via: RequestedVia,
) -> JobOut:
    """Where an uploaded clip (at most MAX_CLIP_S) occurs in the library."""
    staged, _sha, _size = ingest.stage_upload(fileobj, settings.scratch_dir, MAX_CLIP_BYTES)
    try:
        probe = ffmpeg.probe(staged)
    except ffmpeg.MediaError as exc:
        staged.unlink(missing_ok=True)
        raise Invalid(str(exc), code="bad_media") from exc
    if probe.duration_s is not None and probe.duration_s > MAX_CLIP_S:
        staged.unlink(missing_ok=True)
        raise TooLarge(f"a clip is at most {MAX_CLIP_S:.0f} s", code="clip_too_long")
    key = keys.clip_key(uuid.uuid4(), keys.safe_extension(Path(filename).name))
    store.put(key, staged)
    job = flow.create(db, JobKind.find_clip, FindClipParams(upload_key=key), via=via)
    flow.enqueue(db, job)
    db.commit()
    return views.job(db, job)
