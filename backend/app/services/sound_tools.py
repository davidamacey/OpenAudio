"""Whether noise removal and separation can be done now, for the page that offers them, and how a result of
theirs was made."""

from __future__ import annotations

from typing import Any, Final

from pydantic import ValidationError

from app.core.errors import Invalid
from app.db.enums import ModelTask
from app.engine.capability import SPAN_FINDER
from app.engine.reasons import off_in_words
from app.repositories.recordings import MakingRun
from app.schemas.recordings import (
    FindSpans,
    MadeBy,
    Separated,
    SeparateRequest,
    SeparationTool,
    SoundTool,
    SoundTools,
)
from app.services import engine_steps

# The longest part in which the engine looks for a sound. It says so only when it refuses a longer one.
MAX_SEARCH_S: Final = 14400.0
TOO_LONG_TO_SEARCH: Final = (
    "the engine looks for a sound in at most 4 hours at once; choose a shorter part, "
    "or mark the places yourself"
)
# What a run's parameters say of the request; the rest is of the run.
_ASKED: Final = frozenset({*SeparateRequest.model_fields, "size"})


def tools() -> SoundTools:
    """As a request would be answered now (`engine_steps.require_sound`)."""
    off = engine_steps.why_sound_off()

    def state(task: ModelTask) -> dict[str, Any]:
        why = off.get(task.value)
        return {"ready": why is None, "reason": why and off_in_words(task.value, why.reason)}

    finder = engine_steps.span_finder()
    find: list[FindSpans] = ["auto", "on", "off"] if finder.on else ["auto", "off"]
    return SoundTools(
        enhance=SoundTool(**state(ModelTask.enhance)),
        separation=SeparationTool(
            **state(ModelTask.separation),
            find_spans=find,
            find_spans_reason=finder.off and off_in_words(SPAN_FINDER, finder.off.reason),
            find_spans_max_s=MAX_SEARCH_S,
        ),
    )


def check_search_length(
    asked: SeparateRequest, duration_s: float | None, finder: engine_steps.SpanFinder
) -> None:
    """Refuse a part too long to be searched, when the engine would search it. A length nobody knows is
    the engine's to judge."""
    searched = asked.find_spans == "on" or (
        asked.find_spans == "auto" and finder.on and not asked.sound_spans
    )
    end_s = asked.end_s if asked.end_s is not None else duration_s
    if searched and end_s is not None and end_s - (asked.start_s or 0.0) > MAX_SEARCH_S:
        raise Invalid(TOO_LONG_TO_SEARCH)


def made_by(run: MakingRun) -> MadeBy:
    return MadeBy(
        job_id=run.job_id,
        model=run.model,
        revision=run.revision,
        licence=run.licence,
        licence_use=run.licence_use,
        separated=_separated(run.params) if run.kind == ModelTask.separation else None,
    )


def _separated(params: dict[str, Any]) -> Separated | None:
    """None for parameters nobody can read any more: the page then shows the model alone."""
    try:
        asked = SeparateRequest.model_validate({k: v for k, v in params.items() if k in _ASKED})
    except ValidationError:
        return None
    return Separated(
        prompt=asked.prompt,
        start_s=asked.start_s,
        end_s=asked.end_s,
        sound_spans=asked.sound_spans,
        find_spans=asked.find_spans,
        preset=asked.preset if "preset" in params else None,  # a run of before had none
        keep_residual=asked.keep_residual,
        seed=None if asked.seed is None else str(asked.seed),
        watermark=params.get("watermark"),
    )
