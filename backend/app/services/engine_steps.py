"""Which analysis steps the audio engine does now.

Ask before the first query: the engine is on the network, and no database connection waits for it. The
client keeps the answer for a few seconds.
"""

from __future__ import annotations

import logging

from app.core.config import get_settings
from app.engine.client import get_client
from app.engine.errors import EngineError
from app.jobs.params import ENGINE_STEPS
from app.schemas.recordings import EngineStep

log = logging.getLogger(__name__)
NONE: frozenset[EngineStep] = frozenset()


def offered() -> frozenset[EngineStep]:
    """The steps the engine has a slot for. None without an engine, or with one that does not
    answer: the steps this app has a model for then run here."""
    if not get_settings().engine_url:
        return NONE
    try:
        features = get_client().capacity().features
    except EngineError as exc:
        log.warning("the engine does not say what it offers, so it gets no analysis: %s", exc)
        return NONE
    return frozenset(s for s, slot in ENGINE_STEPS.items() if f"jobs.analysis.{slot}" in features)
