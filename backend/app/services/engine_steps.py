"""Which work is the audio engine's, and what it says of what it cannot do now.

With an engine set up, every step it could do goes to it, whatever it answers at the moment: no model of
this app does such a step instead. What the engine lacks is skipped in the job with the engine's own reason,
and so is every step on an install that runs without the engine. A job for an engine that should be there and
does not answer waits a little for it (`engine_job`). Otherwise the same analysis would be made by one model or
another depending on the minute, and a wrong secret would switch the engine off in silence.

Ask `why_off`, `why_sound_off` and `problem` before the first query: the engine is on the network, and no database connection
waits for it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from threading import Lock
from typing import Final

from app.core.config import get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind
from app.engine.capability import SOUND, SlotOff, finder_off, slots_off, sound_off
from app.engine.client import get_client, get_sound_client
from app.engine.errors import EngineError
from app.engine.reasons import NOT_DEPLOYED, off_in_words
from app.jobs.params import ENGINE_STEPS
from app.schemas.recordings import EngineStep

log = logging.getLogger(__name__)
# How long a failure stands before the engine is asked again; the client keeps an answer as long.
FAILED_FOR_S: Final = 10.0


@dataclass(frozen=True)
class _Answer[K: str]:
    off: Mapping[K, SlotOff] = field(default_factory=dict)
    problem: str | None = None  # why the last question had no answer; `off` is then empty
    ask_after: float = 0.0


class _Asked[K: str]:
    """The last answer of one engine in this process, and who is asking: one request waits for the engine
    at a time."""

    def __init__(self, ask: Callable[[], Mapping[K, SlotOff]]) -> None:
        self._ask = ask
        self._asking = Lock()
        self.last: _Answer[K] | None = None

    def answer(self) -> _Answer[K]:
        known = self.last
        if known is not None and time.monotonic() < known.ask_after:
            return known
        if not self._asking.acquire(blocking=known is None):
            assert known is not None
            return known
        try:
            if self.last is known:  # nobody asked while this one waited
                self.last = self._new()
            assert self.last is not None
            return self.last
        finally:
            self._asking.release()

    def _new(self) -> _Answer[K]:
        try:
            return _Answer(self._ask())
        except EngineError as exc:
            log.warning("the engine does not say what it offers: %s", exc)
            return _Answer(problem=str(exc), ask_after=time.monotonic() + FAILED_FOR_S)


def _steps_off() -> Mapping[EngineStep, SlotOff]:
    off = slots_off(get_client().capacity())
    return {step: off[slot] for step, slot in ENGINE_STEPS.items() if slot in off}


_steps = _Asked(_steps_off)
_sound = _Asked(lambda: sound_off(get_sound_client().capacity()))
_finder = _Asked(lambda: finder_off(get_sound_client().capacity()))


def on_engine() -> frozenset[EngineStep]:
    """The steps that go to the engine: all it could do, or none without one. Asks nobody."""
    return frozenset(ENGINE_STEPS) if get_settings().engine_url else frozenset()


def why_off() -> Mapping[EngineStep, SlotOff]:
    """The steps that would be skipped now, by the engine's own answer or because this install has none.
    Empty while it does not answer: nothing is known then, and a job waits for it."""
    settings = get_settings()
    if not settings.engine_url:
        return {}
    if not settings.has_engine:
        return dict.fromkeys(on_engine(), SlotOff(NOT_DEPLOYED))
    return _steps.answer().off


def why_sound_off() -> Mapping[str, SlotOff]:
    """As `why_off`, for noise removal and separation (`capability.SOUND`), which nothing here does
    without an engine."""
    if not get_settings().has_sound_engine:
        return dict.fromkeys(SOUND, SlotOff(NOT_DEPLOYED))
    return _sound.answer().off


def finds_sound_spans() -> bool:
    """Whether separation can look for the places of a sound itself, as the engine advertises it. No while
    that is not known."""
    if not get_settings().has_sound_engine:
        return False
    answer = _finder.answer()
    return answer.problem is None and not answer.off


def require_sound(kind: JobKind) -> None:
    """Refuse a job that nothing can do now, with the reason."""
    if kind in SOUND and (off := why_sound_off().get(kind)):
        raise Conflict(off_in_words(kind, off.reason), code="not_ready")


def problem() -> str | None:
    """Why the engine does not answer, for the operator. None when it does, and where none should."""
    settings = get_settings()
    return _steps.answer().problem if settings.engine_url and settings.has_engine else None


def forget() -> None:
    _steps.last = _sound.last = _finder.last = None
