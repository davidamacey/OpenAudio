"""Which model sets the audio engine lacks, for the operator: every model is a switch, so the app runs
without them and says what is off."""

from __future__ import annotations

import logging
import time
from threading import Lock
from typing import Final

from app.engine.client import EngineModel, get_client
from app.engine.errors import EngineError

log = logging.getLogger(__name__)
# How long one look at the sets is reused.
TTL_S: Final = 30.0
_lock = Lock()
_seen: tuple[float, str | None] | None = None


def problem() -> str | None:
    """The sets the engine cannot serve although they should be there, and the command that installs them;
    None when all are. Ask it only of an engine that answers."""
    global _seen
    with _lock:
        if _seen is None or time.monotonic() - _seen[0] >= TTL_S:
            _seen = (time.monotonic(), _look())
        return _seen[1]


def forget() -> None:
    global _seen
    _seen = None


def _look() -> str | None:
    try:
        sets = get_client().models()
    except EngineError as exc:
        log.warning("the engine does not list its models: %s", exc)
        return f"its models are not known: {exc}"
    lacking = [_words(s) for s in sets if _needed(s) and not s.installed]
    if not lacking:
        return None
    return f"models not installed: {', '.join(lacking)}; run ./openaudio.sh engine-models"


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
