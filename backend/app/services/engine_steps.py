"""Which analysis steps are the audio engine's, and what it says of those it cannot do now.

With an engine set up, every step it could do goes to it, whatever it answers at the moment: no model of
this app does such a step instead. What the engine lacks is skipped in the job with the engine's own reason,
and so is every step on an install that runs without the engine. A job for an engine that should be there and
does not answer waits a little for it (`engine_job`). Otherwise the same analysis would be made by one model or
another depending on the minute, and a wrong secret would switch the engine off in silence.

Ask `why_off` and `problem` before the first query: the engine is on the network, and no database connection
waits for it.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from threading import Lock
from typing import Final

from app.core.config import get_settings
from app.engine.capability import SlotOff, slots_off
from app.engine.client import get_client
from app.engine.errors import EngineError
from app.engine.reasons import NOT_DEPLOYED
from app.jobs.params import ENGINE_STEPS
from app.schemas.recordings import EngineStep

log = logging.getLogger(__name__)
# How long a failure stands before the engine is asked again; the client keeps an answer as long.
FAILED_FOR_S: Final = 10.0


@dataclass(frozen=True)
class _Answer:
    off: Mapping[EngineStep, SlotOff] = field(default_factory=dict)
    problem: str | None = None  # why the last question had no answer; `off` is then empty
    ask_after: float = 0.0


# The last answer in this process, and who is asking: one request waits for the engine at a time.
_last: _Answer | None = None
_asking = Lock()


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
    return _answer().off


def problem() -> str | None:
    """Why the engine does not answer, for the operator. None when it does, and where none should."""
    settings = get_settings()
    return _answer().problem if settings.engine_url and settings.has_engine else None


def forget() -> None:
    global _last
    _last = None


def _answer() -> _Answer:
    global _last
    known = _last
    if known is not None and time.monotonic() < known.ask_after:
        return known
    if not _asking.acquire(blocking=known is None):
        assert known is not None
        return known
    try:
        if _last is known:  # nobody asked while this one waited
            _last = _ask()
        assert _last is not None
        return _last
    finally:
        _asking.release()


def _ask() -> _Answer:
    try:
        off = slots_off(get_client().capacity())
    except EngineError as exc:
        log.warning("the engine does not say what it offers: %s", exc)
        return _Answer(problem=str(exc), ask_after=time.monotonic() + FAILED_FOR_S)
    return _Answer({step: off[slot] for step, slot in ENGINE_STEPS.items() if slot in off})
