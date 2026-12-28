"""Questions about a recording, answered by one of two engines (understanding plan 3.5).

"listen" is a small audio-language model on the GPU that hears the audio (at most ASK_MAX_AUDIO_S per
question). "read" is a text model behind an OpenAI-compatible URL (TEXT_LLM_URL) that never hears
the audio and answers from the analysis alone. Every answer carries a label saying which it was.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from app.analysis.ask_context import LISTEN_LABEL, READ_LABEL
from app.core.config import ListenLayout, Settings
from app.core.errors import Conflict, Invalid
from app.db.enums import AskEngine, JobKind, RequestedVia
from app.db.models import Job, Recording, RecordingQuestion
from app.jobs import flow
from app.ml import catalog
from app.repositories import questions as repo
from app.repositories.paging import decode_cursor, encode_cursor, split_page
from app.schemas.common import Page
from app.schemas.understanding import AskAccepted, AskEngineInfo, AskParams, AskRequest, Question
from app.services import views
from app.services.recordings import get_row, require_ready

LABELS = {AskEngine.listen: LISTEN_LABEL, AskEngine.read: READ_LABEL}
JOB_KINDS = {AskEngine.listen: JobKind.ask_audio, AskEngine.read: JobKind.ask_text}
# The jobs that hear audio with the listen model.
LISTEN_KINDS = frozenset({JobKind.ask_audio, JobKind.caption})
# Why setup put the listen model nowhere (LISTEN_LAYOUT, `listen_layout` in scripts/cards.sh).
LAYOUT_OFF: dict[ListenLayout, str] = {
    "off": "audio questions are switched off on this install (LISTEN_LAYOUT=off)",
    "off_no_room": "the GPU has no room for the model that hears audio beside the audio engine",
    "off_need_unknown": "setup could not find out how much GPU memory the audio engine needs; "
    "run ./setup-openaudio.sh again",
    "off_sound_card": "the card chosen for it is the one for sound separation; name another in "
    "LISTEN_GPU_DEVICE_ID",
    "off_shared_engine": "the model that hears audio needs a card that OpenTranscribe's audio engine does not "
    "use; name one in LISTEN_GPU_DEVICE_ID and run ./setup-openaudio.sh again",
}


def listen_key(settings: Settings) -> str | None:
    """The first listen model in the store (Voxtral, then its fallback)."""
    return next((k for k in catalog.LISTEN_KEYS if catalog.BY_KEY[k].present(settings)), None)


def listen_off_reason(settings: Settings) -> str | None:
    """Why nothing can hear audio now and what works instead, or None. The one place that says so, for the
    questions, the captions, the tool API and the jobs."""
    why = _listen_off(settings)
    if why is None:
        return None
    if catalog.BY_KEY[catalog.TEXT_LLM_KEY].present(settings):
        return f"{why}. Text questions (the read engine) work"
    return f"{why}. Text questions (the read engine) work once TEXT_LLM_URL names a text model"


def _listen_off(settings: Settings) -> str | None:
    if settings.gpu_choice.strip() == "none":
        return "this install runs without a GPU"
    if settings.listen_layout in LAYOUT_OFF:
        return LAYOUT_OFF[settings.listen_layout]
    key = listen_key(settings)
    if key is None:
        return "no audio-language model in the store; run download-models"
    return catalog.vram_shortfall(catalog.BY_KEY[key], catalog.read_gpu(settings))


def engines(settings: Settings) -> list[AskEngineInfo]:
    listen = listen_key(settings)
    listen_off = listen_off_reason(settings)
    read_ready = catalog.BY_KEY[catalog.TEXT_LLM_KEY].present(settings)
    return [
        AskEngineInfo(
            engine=AskEngine.listen,
            ready=listen_off is None,
            reason=listen_off,
            model_key=listen,
            max_audio_s=settings.ask_max_audio_s,
        ),
        AskEngineInfo(
            engine=AskEngine.read,
            ready=read_ready,
            reason=None if read_ready else "TEXT_LLM_URL is not set (the read engine is off)",
            model_key=(settings.text_llm_model or catalog.TEXT_LLM_KEY) if read_ready else None,
        ),
    ]


def require_engine(settings: Settings, engine: AskEngine) -> None:
    info = next(e for e in engines(settings) if e.engine == engine)
    if not info.ready:
        raise Conflict(f"the {engine.value} engine is not ready: {info.reason}", code="not_ready")


def check_range(settings: Settings, rec: Recording, params: AskParams, engine: AskEngine) -> None:
    duration = rec.duration_s or 0.0
    start = params.start_s or 0.0
    end = params.end_s if params.end_s is not None else duration
    if end <= start or start >= duration or end > duration + 0.05:
        raise Invalid(f"the range is outside the recording ({duration:.2f} s)")
    if engine == AskEngine.listen and end - start > settings.ask_max_audio_s:
        raise Invalid(
            f"the listen engine hears at most {settings.ask_max_audio_s:.0f} s: select a shorter "
            "range or use the read engine",
            code="range_too_long",
        )


def to_wire(row: RecordingQuestion, job: Job | None, model_key: str | None) -> Question:
    return Question(
        id=row.public_id,
        engine=row.engine,
        question=row.question,
        answer=row.answer,
        label=LABELS[row.engine],
        start_s=row.start_s,
        end_s=row.end_s,
        status=job.status if job is not None else None,
        error=job.error if job is not None else None,
        job_id=job.public_id if job is not None else None,
        model_key=model_key,
        created_at=row.created_at,
    )


def ask(
    db: Session, settings: Settings, recording_id: UUID, body: AskRequest, *, via: RequestedVia
) -> AskAccepted:
    rec = require_ready(get_row(db, recording_id))
    require_engine(settings, body.engine)
    params = AskParams(question=body.question.strip(), start_s=body.start_s, end_s=body.end_s)
    check_range(settings, rec, params, body.engine)
    question = repo.create(
        db,
        recording_id=rec.id,
        engine=body.engine,
        question=params.question,
        start_s=body.start_s,
        end_s=body.end_s,
    )
    params.question_id = question.public_id
    job = flow.create(db, JOB_KINDS[body.engine], params, via=via, recording_id=rec.id)
    question.job_id = job.id
    flow.enqueue(db, job)
    db.commit()
    return AskAccepted(question=to_wire(question, job, None), job=views.job(db, job))


def questions(db: Session, recording_id: UUID, *, cursor: str | None, limit: int) -> Page[Question]:
    rec = get_row(db, recording_id)
    after = decode_cursor(cursor)
    rows, more = split_page(repo.page(db, rec.id, after=after, limit=limit), limit)
    nxt = encode_cursor(rows[-1][0].public_id) if more else None
    return Page(items=[to_wire(q, j, k) for q, j, k in rows], next_cursor=nxt)
