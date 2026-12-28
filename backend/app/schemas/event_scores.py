"""Sound events at another threshold, from the scores a run stored."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.common import Wire

Threshold = Annotated[float, Field(ge=0, le=1)]


class EventScores(BaseModel):
    """What the sensitivity control works with. Without `scores_id` it cannot: `unavailable` says why, and
    is null too when the audio engine never looked for events in this recording. `approximate`: the events
    the recording has now were kept from stored scores; only a new analysis brings the engine's own back."""

    scores_id: str | None = None
    unavailable: str | None = None
    threshold: float | None = (
        None  # of the events there are now; null: the engine's own, for each sound
    )
    lowest_threshold: float = 0.0  # below it the stored scores cannot answer
    top_k: int | None = None  # only this many labels of each window are stored; null: all
    approximate: bool = False
    incomplete: str | None = None  # why the scores do not cover the whole recording


class FoundEvent(BaseModel):
    start_s: float
    end_s: float
    label: str
    confidence: float


class EventPreview(BaseModel):
    """`scores_id` is of the scores it was made from: `keep` wants it back."""

    scores_id: str
    threshold: float
    events: list[FoundEvent]


class KeepThreshold(Wire):
    scores_id: str = Field(min_length=64, max_length=64)
    threshold: Threshold
