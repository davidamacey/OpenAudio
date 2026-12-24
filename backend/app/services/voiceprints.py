"""Recordings whose voiceprints another model made than the one in use: they stay as they are, are compared
only with each other, and are analysed again when somebody asks for it."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.repositories import voiceprints as repo
from app.schemas.speakers import Voiceprints
from app.services import analysis_defaults, engine_steps


def _in_use(db: Session) -> list[int] | None:
    """The spaces that need nothing; None where nothing could analyse a recording again. Empty: every
    voiceprint there is comes from before the engine."""
    by_engine = "diarization" in engine_steps.on_engine()
    if by_engine and (
        not get_settings().has_engine or "diarization" in analysis_defaults.switched_off(db)
    ):
        return None
    newest = repo.newest(db, by_engine=by_engine)
    return repo.comparable(db, newest) if newest is not None else []


def outdated(db: Session) -> Voiceprints:
    spaces = _in_use(db)
    count = 0 if spaces is None else repo.count_outside(db, spaces)
    return Voiceprints(recordings_to_analyze=count)


def recordings_to_analyze(db: Session) -> list[int]:
    spaces = _in_use(db)
    return [] if spaces is None else repo.recordings_outside(db, spaces)
