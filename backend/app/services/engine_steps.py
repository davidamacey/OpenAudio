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
from dataclasses import dataclass
from threading import Lock
from typing import Final, Literal

from app.core.config import get_settings
from app.core.errors import Conflict
from app.db.enums import JobKind
from app.engine._gen import engine_pb2 as pb
from app.engine.capability import SOUND, SPAN_FINDER, SlotOff, finder_off, slots_off
from app.engine.client import get_client, get_sound_client
from app.engine.errors import EngineError
from app.engine.reasons import NOT_DEPLOYED, off_in_words
from app.engine.routing import sound_route
from app.jobs.params import ENGINE_STEPS
from app.schemas.recordings import EngineStep, FindSpans

log = logging.getLogger(__name__)
# How long a failure stands before the engine is asked again; the client keeps an answer as long.
FAILED_FOR_S: Final = 10.0


type EngineName = Literal["main", "sound"]


@dataclass(frozen=True)
class Answer:
    capacity: pb.CapacityResponse | None = None
    problem: str | None = None  # why the last question had no answer
    ask_after: float = 0.0


class _Asked:
    """The last answer of one engine in this process, and who is asking: one request waits for the engine
    at a time."""

    def __init__(self, ask: Callable[[], pb.CapacityResponse]) -> None:
        self._ask = ask
        self._asking = Lock()
        self.last: Answer | None = None

    def answer(self) -> Answer:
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

    def known(self) -> pb.CapacityResponse:
        """What it said; raises while it does not answer."""
        answer = self.answer()
        if answer.capacity is None:
            raise EngineError(answer.problem or "")
        return answer.capacity

    def _new(self) -> Answer:
        try:
            return Answer(self._ask())
        except EngineError as exc:
            log.warning("the engine does not say what it offers: %s", exc)
            return Answer(problem=str(exc), ask_after=time.monotonic() + FAILED_FOR_S)


_main = _Asked(lambda: get_client().capacity())
_sound = _Asked(lambda: get_sound_client().capacity())


def _engines() -> dict[EngineName, _Asked]:
    """The engines of this install, in the order in which one is looked for to make a file, as
    `client.sound_clients`."""
    settings = get_settings()
    found: dict[EngineName, _Asked] = {"sound": _sound} if settings.engine_sound_url else {}
    if settings.engine_url and settings.has_engine:
        found["main"] = _main
    return found


def answers() -> dict[EngineName, Answer]:
    """What each engine of this install says of itself, or why it does not. `sound` only with a second one."""
    return {name: engine.answer() for name, engine in _engines().items()}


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
    capacity = _main.answer().capacity
    off = slots_off(capacity) if capacity is not None else {}
    return {step: off[slot] for step, slot in ENGINE_STEPS.items() if slot in off}


def why_sound_off() -> Mapping[str, SlotOff]:
    """As `why_off`, for noise removal and separation (`capability.SOUND`), which nothing here does
    without an engine. By the engine that would get the job (`routing.sound_route`); nothing is said of
    one whose engine does not answer."""
    engines = _engines().values()
    if not engines:
        return dict.fromkeys(SOUND, SlotOff(NOT_DEPLOYED))
    off = {}
    for task in SOUND:
        try:
            route = sound_route(task, engines, _Asked.known)
        except EngineError:
            continue
        if route.off is not None:
            off[task] = route.off
    return off


@dataclass(frozen=True)
class SpanFinder:
    """Whether separation can look for the places of a sound itself. Neither `on` nor `off`: not known."""

    on: bool = False
    off: SlotOff | None = None


def span_finder() -> SpanFinder:
    """By the engine that would separate: that one looks, whatever the other can do."""
    if not (engines := _engines().values()):
        return SpanFinder(off=SlotOff(NOT_DEPLOYED))
    try:
        route = sound_route("separation", engines, _Asked.known)
    except EngineError:
        return SpanFinder()
    off = finder_off(route.capacity)
    return SpanFinder(on=off is None, off=off)


def require_finder(asked: FindSpans, off: SlotOff | None) -> None:
    """Refuse a separation that insists on a search nothing can do now, with the reason."""
    if asked == "on" and off is not None:
        raise Conflict(off_in_words(SPAN_FINDER, off.reason), code="not_ready")


def require_sound(kind: JobKind) -> None:
    """Refuse a job that nothing can do now, with the reason."""
    if kind in SOUND and (off := why_sound_off().get(kind)):
        raise Conflict(off_in_words(kind, off.reason), code="not_ready")


def problem() -> str | None:
    """Why the engine does not answer, for the operator. None when it does, and where none should."""
    settings = get_settings()
    return _main.answer().problem if settings.engine_url and settings.has_engine else None


def forget() -> None:
    _main.last = _sound.last = None
