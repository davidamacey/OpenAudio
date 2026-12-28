"""Which engine makes a file, noise removal or separation, on an install with two.

The engines are asked in a fixed order, the one for sounds first, and each says itself what it serves
(`CapacityResponse`). The first that has the work keeps it, also while it cannot do it now (paused, no room, no
licence): its reason is then the answer, or SAM Audio would be loaded beside speech whenever its own card is
busy. For the same reason an engine that does not answer ends the search: what it has is not known, and no other
takes its place. Only an engine that answers that it does not have the work passes it on.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Final

from app.engine._gen import engine_pb2 as pb
from app.engine.capability import NOT_INSTALLED, NOT_OFFERED, SlotOff, sound_off

# The reasons that say that an engine does not have the work at all.
_NOT_ITS: Final = frozenset({NOT_OFFERED, NOT_INSTALLED, "not_in_stack", "no_job"})


@dataclass(frozen=True)
class Route[E]:
    engine: E
    capacity: pb.CapacityResponse
    off: SlotOff | None  # why it would not do it now


def sound_route[E](
    task: str, engines: Iterable[E], ask: Callable[[E], pb.CapacityResponse]
) -> Route[E]:
    """The engine for `task` (`capability.SOUND`). When none has it, the first with its reason. What `ask`
    raises for an engine that does not answer is raised here. ValueError without an engine."""
    nobody: Route[E] | None = None
    for engine in engines:
        capacity = ask(engine)
        off = sound_off(capacity).get(task)
        route = Route(engine, capacity, off)
        if off is None or off.reason not in _NOT_ITS:
            return route
        nobody = nobody or route
    if nobody is None:
        raise ValueError("no engine is set up")
    return nobody
