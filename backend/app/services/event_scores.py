"""The sound events of a recording at another threshold, from the scores its current run stored: no model
runs. A preview changes nothing; `keep` makes a new run of the same scores."""

from __future__ import annotations

from typing import Any, Final, NamedTuple
from uuid import UUID

from sqlalchemy.orm import Session

from app.analysis.event_rule import refusal, window_rule
from app.analysis.window_events import (
    MAX_EVENTS,
    TooManyEvents,
    WindowRule,
    covers,
    find_events,
    lowest_threshold,
)
from app.core.errors import Conflict, Invalid
from app.db.enums import Layer, ModelTask, Source
from app.engine.reasons import in_words
from app.ml.runtime import EventTag
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.repositories.run_scores import CurrentRun
from app.schemas.common import Count
from app.schemas.event_scores import EventPreview, EventScores, FoundEvent, KeepThreshold
from app.services.recordings import get_row
from app.storage.base import Storage, remove_files
from app.storage.scores import StoredScores, WindowScores, read_scores

# The rule of `analysis.window_events`, beside the engine's own `rules_version`. Raise it when a change
# of the rule changes events.
RULES_VERSION: Final = "openaudio-windows-3"
_EVENTS: Final = ModelTask.events
# The reasons of an analysis that are about its table; the others are about its windows.
_NO_TABLE: Final = frozenset({"result_too_large", "internal"})
_LOOKS: Final = 2  # at the current run, when its file goes before it is read


class _Table(NamedTuple):
    stored: StoredScores
    scores: WindowScores
    rule: WindowRule


class _Look(NamedTuple):
    """The current run with its scores, or why nothing can be made of the ones it stored."""

    run: CurrentRun | None
    table: _Table | None = None
    problem: Conflict | None = None


def available(db: Session, store: Storage, recording_id: UUID) -> EventScores:
    rec_id = get_row(db, recording_id).id
    run, table, problem = _open(db, store, rec_id)
    if run is None:
        reason = repo.last_reason(db, rec_id, _EVENTS)
        why = f"The last analysis found no sound events: {in_words(reason)}." if reason else None
        return EventScores(unavailable=why)
    if run.outcome is None:
        return EventScores()
    reason = run.outcome.reason
    if problem is not None:
        why = f"The sensitivity cannot be changed: {problem.detail}."
        return EventScores(unavailable=why, approximate=run.approximate)
    if table is None:
        why = in_words(reason) if reason in _NO_TABLE else "its model gives none for each moment"
        return EventScores(
            unavailable=f"This analysis has no scores to work with: {why}. To change how many sound "
            "events there are, set one threshold on the Settings page and analyse the recording again."
        )
    lowest = lowest_threshold(table.scores, table.rule)
    if lowest > 1:
        return EventScores(
            unavailable="Too few scores of each moment are stored to find the events again."
        )
    return EventScores(
        scores_id=table.stored.sha256,
        threshold=run.params.get("event_threshold"),
        lowest_threshold=lowest,
        top_k=table.stored.top_k,
        approximate=run.approximate,
        incomplete=in_words(reason) if reason else None,
    )


def preview(db: Session, store: Storage, recording_id: UUID, threshold: float) -> EventPreview:
    stored, events = _events(db, store, recording_id, threshold)
    return EventPreview(
        scores_id=stored.sha256,
        threshold=threshold,
        events=[
            FoundEvent(
                start_s=e.start_s, end_s=e.end_s, label=e.label, confidence=_share(e.confidence)
            )
            for e in events
        ],
    )


def keep(db: Session, store: Storage, recording_id: UUID, body: KeepThreshold) -> Count:
    """The events are worked out before the lock is taken, and written only when the scores they came from
    are still the current ones. Only a new analysis brings back the ones they replace."""
    rec_id = get_row(db, recording_id).id
    stored, events = _events(db, store, recording_id, body.threshold)
    repo.lock_recording(db, rec_id)
    before = run_scores.current(db, rec_id, _EVENTS)
    if before is None:
        get_row(db, recording_id)  # it was deleted meanwhile: not found
        raise _replaced()
    # The whole row: the names are not in the file, whose hash the caller has.
    if body.scores_id != stored.sha256 or before.scores != stored:
        raise _replaced()
    run = repo.start_run(
        db,
        recording_id=rec_id,
        job_id=None,
        kind=_EVENTS,
        model_version_id=before.model_version_id,
        params={
            **before.params,
            "event_threshold": body.threshold,
            "rules_version": RULES_VERSION,
            run_scores.RETHRESHOLD: True,
        },
        # A part of the recording's scores gives a part of its events.
        outcome=before.outcome,
        engine_version=before.engine_version,
    )
    repo.add_annotations(db, [_row(e, rec_id, run.id) for e in events])
    run_scores.move(db, before.id, run.id)
    retired = repo.make_current(db, run.id)
    db.commit()
    remove_files(store, retired)
    return Count(count=len(events))


def _row(event: EventTag, recording_id: int, run_id: int) -> dict[str, Any]:
    return {
        "recording_id": recording_id,
        "run_id": run_id,
        "layer": Layer.event,
        "source": Source.model,
        "start_s": event.start_s,
        "end_s": event.end_s,
        "label": event.label,
        "confidence": _share(event.confidence),
        "attrs": {},
    }


def _share(score: float) -> float:
    return min(1.0, max(0.0, score))


def _events(
    db: Session, store: Storage, recording_id: UUID, threshold: float
) -> tuple[StoredScores, list[EventTag]]:
    """The events at `threshold`, with the scores they come from."""
    _, table, problem = _open(db, store, get_row(db, recording_id).id)
    if problem is not None:
        raise problem
    if table is None:
        raise Conflict("this recording has no stored scores of its sound events", code="no_scores")
    stored, scores, rule = table
    limits = rule.at(threshold)
    if not covers(scores, limits):
        lowest = lowest_threshold(scores, rule)
        raise Invalid(
            f"only the {stored.top_k} highest scores of each moment are stored: they do not say what "
            f"there is below a threshold of {lowest:.2f}",
            code="threshold_too_low",
        )
    try:
        events = find_events(scores, stored.labels, rule, limits)
    except TooManyEvents:
        raise Invalid(
            f"more than {MAX_EVENTS} sound events at this sensitivity; lower it",
            code="too_many_events",
        ) from None
    return stored, events


def _open(db: Session, store: Storage, recording_id: int) -> _Look:
    """The current run and its scores. The transaction is ended before the file is read, so no connection
    waits for it; a job that replaces the run in between removes the file, and the new run is read."""
    gone = None
    for _ in range(_LOOKS):
        run = run_scores.current(db, recording_id, _EVENTS)
        db.commit()
        if run is None or run.scores is None:
            return _Look(run)
        why = refusal(run.scores.declared)
        if why is not None:
            return _Look(run, problem=Conflict(why, code="scores_unusable"))
        if run.scores.storage_key == gone:
            lost = "the file with its scores is missing; analyse the recording again"
            return _Look(run, problem=Conflict(lost, code="no_scores"))
        try:
            scores = read_scores(store, run.scores)
            rule = window_rule(run.scores.declared or {})
            return _Look(run, _Table(run.scores, scores, rule))
        except FileNotFoundError:
            gone = run.scores.storage_key
    raise _replaced()


def _replaced() -> Conflict:
    return Conflict("the analysis was replaced meanwhile; look again", code="scores_replaced")
