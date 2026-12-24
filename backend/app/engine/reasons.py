"""Why a slot has no result, or a part of one, in words: for a job's summary and for the page."""

from __future__ import annotations

from typing import Final

from app.engine.analysis_result import MALFORMED, NO_REPORT
from app.engine.capability import AFTER_RESTART

# The operator keeps the step off (`AnalysisSettings.engine_steps_off`).
SWITCHED_OFF: Final = "switched_off"
# This install runs without the engine (`Settings.has_engine`): a choice, nothing to wait for.
NOT_DEPLOYED: Final = "not_deployed"
# It should be there and did not answer (`engine_job.UNREACHABLE_FOR`).
UNREACHABLE: Final = "unreachable"

WHY: Final[dict[str, str]] = {
    "deadline": "it did not finish in time",
    "does_not_fit": "its model does not fit on the card",
    "no_room": "there was no room for its model on the card",
    "paused": "it is paused on the engine",
    "live_open": "live sessions had the card",
    "not_in_stack": "the engine has no model for it",
    "not_installed": "its model is not installed on the engine",
    "not_offered": "the engine does not offer it",
    "licence": "the licence of its model is not accepted on the engine",
    "load_failed": "its model could not be loaded",
    "no_turns": "there was no speech to judge",
    "needs_original": "it needs the original file",
    "hits_truncated": "more was found than a result holds",
    "result_too_large": "the recording is too long to keep the score of every window",
    # Ours.
    AFTER_RESTART: "the engine serves it after its next start",
    SWITCHED_OFF: "it is switched off in the settings",
    NOT_DEPLOYED: "the audio engine is not deployed on this install",
    UNREACHABLE: "the audio engine could not be reached",
    MALFORMED: "the engine's answer for it could not be read",
    NO_REPORT: "the engine did not say how it ended",
}


def in_words(reason: str) -> str:
    """The engine's code or ours; a newer engine may have codes this list lacks."""
    return WHY.get(reason, f"the engine says {reason}")
