"""Which analysis steps the audio engine does now.

A step runs in this app only when there is no engine, or when an engine that answers does not offer it. One
that does not answer still gets its steps: the job waits for it. Otherwise the same analysis would be made by
one model or another depending on the minute, and a wrong secret would switch the engine off in silence.

Ask before the first query: the engine is on the network, and no database connection waits for it.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from threading import Lock
from typing import Final

from app.core.config import get_settings
from app.engine.client import get_client
from app.engine.errors import EngineError
from app.jobs.params import ENGINE_STEPS
from app.schemas.recordings import EngineStep

log = logging.getLogger(__name__)
NONE: frozenset[EngineStep] = frozenset()
# How long a failure stands before the engine is asked again; the client keeps an answer as long.
FAILED_FOR_S: Final = 10.0


@dataclass(frozen=True)
class _Offer:
    steps: frozenset[EngineStep]
    problem: str | None = None  # why the last question had no answer; `steps` is then from before
    ask_after: float = 0.0


# The last answer in this process, and who is asking: one request waits for the engine at a time.
_last: _Offer | None = None
_asking = Lock()


def offered() -> frozenset[EngineStep]:
    """The steps that go to the engine. None without one; when it does not answer, those it offered last,
    or all it could offer."""
    return _offer().steps if get_settings().engine_url else NONE


def problem() -> str | None:
    """Why the engine does not answer, for the operator. None when it does, and without an engine."""
    return _offer().problem if get_settings().engine_url else None


def forget() -> None:
    global _last
    _last = None


def _offer() -> _Offer:
    global _last
    known = _last
    if known is not None and time.monotonic() < known.ask_after:
        return known
    if not _asking.acquire(blocking=known is None):
        assert known is not None
        return known
    try:
        if _last is known:  # nobody asked while this one waited
            _last = _ask(known)
        assert _last is not None
        return _last
    finally:
        _asking.release()


def _ask(known: _Offer | None) -> _Offer:
    try:
        features = get_client().capacity().features
    except EngineError as exc:
        log.warning("the engine does not say what it offers: %s", exc)
        steps = known.steps if known is not None else frozenset(ENGINE_STEPS)
        return _Offer(steps, str(exc), time.monotonic() + FAILED_FOR_S)
    return _Offer(
        frozenset(s for s, slot in ENGINE_STEPS.items() if f"jobs.analysis.{slot}" in features)
    )
