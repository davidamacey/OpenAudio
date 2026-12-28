"""What the audio engine lacks or cannot run now, for the operator: every model is a switch, so the app runs
without them and says what is off."""

from __future__ import annotations

import logging
import time
from collections.abc import Collection, Mapping
from threading import Lock
from typing import Final

from app.core.config import get_settings
from app.engine.capability import NOT_INSTALLED, SOUND, SlotOff
from app.engine.client import EngineModel, get_client
from app.engine.errors import STORE_READ_ONLY, EngineError
from app.engine.owner import LIBRARY
from app.engine.reasons import in_words, off_in_words
from app.schemas.recordings import EngineStep
from app.services import engine_steps

log = logging.getLogger(__name__)
# How long one look at the sets is reused.
TTL_S: Final = 30.0
# Why a set that is there does not run, as the contract's codes; the others say it was not chosen.
NOT_READY: Final = frozenset({"paused", "load_failed", "does_not_fit", "no_room", "live_open"})
_COMMAND: Final = "./openaudio.sh engine-models"
_lock = Lock()
_seen: tuple[float, list[EngineModel] | str] | None = None


def problem(steps: Collection[EngineStep]) -> str | None:
    """The sets the engine cannot serve although its stack or one of `steps` needs them, with how to
    install them, and what is there and does not run. None when all is well. Ask it only of an engine
    that answers."""
    sets = _sets()
    if isinstance(sets, str):
        return f"its models are not known: {sets}"
    # In a shared engine the sets that no step here needs are OpenTranscribe's business.
    ours = [] if get_settings().engine_shared else sets
    off = engine_steps.why_off()
    off = {step: off[step] for step in sorted(steps) if step in off}
    installing = {s.name: s.installing for s in sets if s.installing}
    of_steps = {
        name: words for step, why in off.items() for name, words in _missing(step, why).items()
    }
    lacking = {s.name: _words(s) for s in ours if _needed(s) and not s.installed} | of_steps
    waiting = {name: words for name, words in installing.items() if name in lacking}
    waiting |= {
        s.name: in_words(s.off_reason)
        for s in ours
        if s.in_stack and s.installed and s.off_reason in NOT_READY
    }
    waiting |= {
        step: in_words(why.reason)
        for step, why in off.items()
        if why.reason != NOT_INSTALLED and not waiting.keys() & set(why.choices)
    }
    parts = []
    if missing := [words for name, words in lacking.items() if name not in installing]:
        chosen = bool(of_steps.keys() - installing.keys())
        parts.append(f"models not installed: {', '.join(missing)}; {_how_to_install(chosen)}")
    if waiting:
        what = ", ".join(f"{name} ({words})" for name, words in waiting.items())
        parts.append(f"engine not ready: {what}")
    return "; ".join(parts) or None


def failed_change() -> str | None:
    """Why a model that somebody wanted to install or convert through the engine is not, when its folder is
    read-only. No fault of the engine: what it has runs as before."""
    if get_settings().engine_shared:
        return None  # nobody changes its models here
    sets = _sets()
    failed = not isinstance(sets, str) and any(s.store_read_only for s in sets)
    return STORE_READ_ONLY if failed else None


def sound_problem() -> str | None:
    """What a sound engine that answers cannot do, when that is all of its work or a part that is there and
    does not run. A part nobody installed beside one that runs was not chosen."""
    off = engine_steps.why_sound_off()
    if len(off) < len(SOUND) and not any(why.reason in NOT_READY for why in off.values()):
        return None
    parts = [off_in_words(task, why.reason) for task, why in off.items()]
    if any(why.reason == NOT_INSTALLED for why in off.values()):
        parts.append(f"run {_COMMAND} --choose")
    return "; ".join(parts)


def _how_to_install(chosen: bool) -> str:
    """`chosen`: a set that is only installed when somebody asks for it is among them."""
    if get_settings().engine_shared:
        return f"install them in {LIBRARY}"
    return f"run {_COMMAND}{' --choose' if chosen else ''}"


def forget() -> None:
    global _seen
    _seen = None


def _sets() -> list[EngineModel] | str:
    """Every set of the engine, or why it does not list them."""
    global _seen
    with _lock:
        if _seen is None or time.monotonic() - _seen[0] >= TTL_S:
            _seen = (time.monotonic(), _look())
        return _seen[1]


def _look() -> list[EngineModel] | str:
    try:
        return get_client().models()
    except EngineError as exc:
        log.warning("the engine does not list its models: %s", exc)
        return str(exc)


def _missing(step: EngineStep, why: SlotOff) -> Mapping[str, str]:
    """The sets to install for a step whose model is not there: those a new install takes, else any one of
    its choices."""
    if why.reason != NOT_INSTALLED:
        return {}
    if why.defaults:
        return {name: f"{name} (for {step})" for name in why.defaults}
    if why.choices:
        return {" or ".join(why.choices): f"{' or '.join(why.choices)} (for {step})"}
    return {step: f"the model for {step}"}


def _needed(model: EngineModel) -> bool:
    """A set the engine's stack starts with, or one that somebody installed and that is not whole. A set
    whose licence nobody accepted was never chosen."""
    if not model.in_stack:
        return False
    if not model.optional:
        return True
    chosen = model.licence_accepted or not model.licence_required
    return chosen and model.state in ("stale", "failed")


def _words(model: EngineModel) -> str:
    if model.state == "stale":
        return f"{model.name} (another version)"
    if model.state == "failed":
        return f"{model.name} (damaged)"
    return model.name
