"""Understanding a recording: excerpt and voice measures, quality, search, matches, clip finding and
questions (understanding plan 3.5)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Query, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.api.deps import Config, Db, Store
from app.db.enums import RequestedVia
from app.schemas.common import Limit, Page
from app.schemas.jobs import Job
from app.schemas.understanding import (
    MAX_MATCHES,
    MAX_SEARCH_LIMIT,
    AskAccepted,
    AskEngineInfo,
    AskRequest,
    ClipRange,
    Measure,
    Question,
    RecordingMatches,
    RecordingQuality,
    SearchResults,
    SimilarRequest,
)
from app.services import ask, matches, measure, quality, search

router = APIRouter(tags=["understanding"])
ACCEPTED = status.HTTP_202_ACCEPTED
UI = RequestedVia.ui
Seconds = Annotated[float, Query(ge=0)]


@router.get(
    "/recordings/{recording_id}/excerpt",
    response_class=Response,
    responses={200: {"content": {"audio/wav": {}}}},
)
def excerpt(db: Db, store: Store, recording_id: UUID, start_s: Seconds, end_s: Seconds) -> Response:
    """A stretch of at most 120 s as 16-bit WAV at the recording's own rate (spectrogram view)."""
    return Response(
        measure.excerpt_wav(db, store, recording_id, start_s, end_s), media_type="audio/wav"
    )


@router.get("/recordings/{recording_id}/measure")
def measure_voice(
    db: Db, store: Store, recording_id: UUID, start_s: Seconds, end_s: Seconds
) -> Measure:
    """Pitch, formants, HNR, jitter and shimmer of at most 30 s (Praat via Parselmouth)."""
    return measure.measure(db, store, recording_id, start_s, end_s)


@router.get("/recordings/{recording_id}/quality")
def recording_quality(db: Db, recording_id: UUID) -> RecordingQuality:
    return quality.recording_quality(db, recording_id)


@router.get("/search", responses={503: {"description": "The search model did not answer"}})
async def search_audio(
    db: Db,
    settings: Config,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    collection: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_SEARCH_LIMIT)] = 20,
) -> SearchResults:
    """Recordings and time ranges that sound like a description ("a dog barks near traffic")."""
    vector = await search.embed_query(settings, q.strip())
    return await run_in_threadpool(
        lambda: search.search(db, vector, collection=collection, limit=limit)
    )


@router.post("/search/similar")
def search_similar(db: Db, body: SimilarRequest) -> SearchResults:
    """Audio that sounds like a range of a recording (its stored windows, no model call)."""
    return search.similar(db, body)


@router.get("/recordings/{recording_id}/matches")
def recording_matches(
    db: Db,
    recording_id: UUID,
    limit: Annotated[int, Query(ge=1, le=MAX_MATCHES)] = 200,
) -> RecordingMatches:
    """Other recordings that share audio with this one (duplicates, excerpts, overlaps),
    duplicates first."""
    return matches.recording_matches(db, recording_id, limit=limit)


@router.post("/recordings/{recording_id}/find-clip", status_code=ACCEPTED)
def find_range(db: Db, recording_id: UUID, body: ClipRange) -> Job:
    """Find where else a stretch (at most 60 s) of this recording occurs."""
    return matches.find_range(db, recording_id, body, via=UI)


@router.post("/find-clip", status_code=ACCEPTED)
def find_upload(
    db: Db,
    store: Store,
    settings: Config,
    file: Annotated[UploadFile, File(description="An audio clip of at most 60 s")],
) -> Job:
    """Find where an uploaded clip occurs in the library."""
    return matches.find_upload(db, store, settings, file.file, file.filename or "clip", via=UI)


@router.post("/recordings/{recording_id}/ask", status_code=ACCEPTED)
def ask_question(db: Db, settings: Config, recording_id: UUID, body: AskRequest) -> AskAccepted:
    return ask.ask(db, settings, recording_id, body, via=UI)


@router.get("/recordings/{recording_id}/questions")
def list_questions(
    db: Db, recording_id: UUID, cursor: str | None = None, limit: Limit = 50
) -> Page[Question]:
    return ask.questions(db, recording_id, cursor=cursor, limit=limit)


@router.get("/ask/engines")
def ask_engines(settings: Config) -> list[AskEngineInfo]:
    return ask.engines(settings)
