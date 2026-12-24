"""Several analysis steps in one engine job (`understand`): the engine reads the recording once, and
everything it found is written in one transaction, one run per step.

No database session is open while the engine works. A step without a result leaves the recording's
current one in place, and its own run says why it has none.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Final

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.enums import ModelTask, Source
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import MAX_WINDOWS, TurnWindow, build_request, turn_windows
from app.engine.analysis_result import Found, SlotEnd, read_slot, slot_ends
from app.engine.client import EngineClient, get_client
from app.engine.errors import EngineBroken, EngineBusy, EngineError, EngineRefused
from app.jobs.params import ENGINE_STEPS, NEEDS_SPEECH, UnderstandParams
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.schemas.recordings import EngineStep
from app.storage.base import remove_files
from app.storage.scores import StoredScores, write_scores
from app.workers.context import JobBusy, JobContext, JobFailed
from app.workers.handlers.measures import speech_turns

log = logging.getLogger(__name__)

# The engine returns what is done by its deadline; this side waits a little longer for that answer.
# Both end before the reaper takes the job for lost (`tasks.reap_stale_jobs`).
DEADLINE_S: Final = 5 * 3600
ANSWER_S: Final = 300
# Before a second try with an engine that broke, for its restart.
BROKEN_WAIT_S: Final = 60.0
WRITING: Final = 0.95  # progress when the engine is done and the rows are not

_TASKS: Final[dict[EngineStep, ModelTask]] = {
    "events": ModelTask.events,
    "emotion": ModelTask.emotion,
    "language": ModelTask.language,
    "noise": ModelTask.noise,
}
_WHY: Final[dict[str, str]] = {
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
}


@dataclass(frozen=True)
class _Outcome:
    step: EngineStep
    end: SlotEnd
    found: Found | None  # None: the slot has no result


@dataclass
class _Written:
    """What a transaction has put down so far; decides which files go when it fails."""

    new_files: list[str] = field(default_factory=list)
    run_ids: list[int] = field(default_factory=list)
    replaced: list[str] = field(default_factory=list)


def run_understand(ctx: JobContext) -> None:
    params = UnderstandParams.model_validate(ctx.params)
    turns, looked = speech_turns(ctx)
    blind = [s for s in params.steps if s in NEEDS_SPEECH]
    if blind and not looked and not turns:
        raise JobFailed(
            f"{', '.join(blind)}: run speaker or speech detection first, to know where speech is"
        )
    # A recording without speech still has a background.
    silent = [] if turns else [s for s in blind if s != "noise"]
    notes = [f"No speech in this recording, so nothing for {s}." for s in silent]
    steps = [s for s in params.steps if s not in silent]
    if not steps:
        ctx.summary, ctx.result = " ".join(notes), {"steps": {}}
        return
    windows = turn_windows(turns)
    if len(windows) == MAX_WINDOWS:
        notes.append(f"Only the {MAX_WINDOWS} longest pieces of speech were asked about.")
    with _engine_errors(ctx) as client:
        outcomes, engine_version = _ask(ctx, client, params, steps, windows)
    _store(ctx, outcomes, engine_version, params)
    _report(ctx, outcomes, notes)


@contextmanager
def _engine_errors(ctx: JobContext) -> Iterator[EngineClient]:
    """The engine's client; each of its failures as what the job does next."""
    client: EngineClient | None = None
    try:
        client = get_client()
        yield client
    except EngineBusy as exc:
        raise JobBusy(str(exc), exc.retry_after_s) from exc
    except EngineRefused as exc:
        raise JobFailed(str(exc)) from exc
    except EngineBroken as exc:
        if not ctx.last_try:
            # The engine may still work on it: the next try finds the job by its id.
            raise JobBusy(str(exc), BROKEN_WAIT_S, counted=True) from exc
        if client is not None:
            _give_up(client, str(ctx.public_id))
        raise JobFailed(str(exc)) from exc


def _give_up(client: EngineClient, job_id: str) -> None:
    try:
        client.cancel(job_id)
    except EngineError as exc:
        log.warning("engine job %s was not cancelled: %s", job_id, exc)


def _ask(
    ctx: JobContext,
    client: EngineClient,
    params: UnderstandParams,
    steps: Sequence[EngineStep],
    windows: Sequence[TurnWindow],
) -> tuple[list[_Outcome], str]:
    rec = ctx.require_recording()
    key = rec.original_key or rec.canonical_key
    if key is None:
        raise JobFailed(f"recording {rec.name!r} has no audio file")
    # Another engine may be there than when the job was made.
    asked = [s for s in steps if client.offers(f"jobs.analysis.{ENGINE_STEPS[s]}")]
    if not asked:
        raise JobFailed(f"the engine does not offer {', '.join(steps)}")
    request = build_request(
        job_id=ctx.public_id,
        recording_id=rec.public_id,
        key=key,
        duration_s=rec.duration_s,
        slots=[ENGINE_STEPS[s] for s in asked],
        windows=windows,
        options=params.options,
        deadline_s=DEADLINE_S,
    )
    done = 0.0

    def on_event(event: pb.JobEvent) -> None:
        nonlocal done
        # The other stages count from 0 again.
        if event.progress.stage == pb.PROGRESS_STAGE_ANALYSE:
            done = max(done, min(WRITING, event.progress.fraction))

    result = client.run_job(
        request,
        on_tick=lambda: ctx.progress(done),
        timeout_s=DEADLINE_S + ANSWER_S,
        on_event=on_event,
    )
    ctx.progress(WRITING, force=True)
    ends = slot_ends(result.analysis)
    outcomes = []
    for step in steps:
        slot = ENGINE_STEPS[step]
        end = ends.get(slot) if step in asked else SlotEnd(slot, "skipped", "not_offered")
        if end is None:
            raise JobFailed(f"the engine did not say how {step} ended")
        found = read_slot(end, result.analysis, windows) if end.has_result else None
        outcomes.append(_Outcome(step, end, found))
    return outcomes, result.provenance.engine_version or client.capacity().engine_version


def _start_run(
    db: Session,
    ctx: JobContext,
    outcome: _Outcome,
    engine_version: str,
    params: UnderstandParams,
) -> int:
    """The run of one slot; the only place that names how the engine ended it."""
    end, kind = outcome.end, _TASKS[outcome.step]
    version_id = None
    if end.model is not None:
        version_id = repo.model_version_id(
            db,
            end.model.id,
            # Measured without a model: its rules are what can change.
            end.model.revision or end.model.rules_version,
            kind,
            end.model.license,
            end.model.licence_use or None,
        )
    kept = dict(outcome.found.params) if outcome.found is not None else {}
    if outcome.step == "events":
        kept["event_threshold"] = params.options.event_threshold
    return repo.start_run(
        db,
        recording_id=ctx.require_recording().id,
        job_id=ctx.job_id,
        kind=kind,
        model_version_id=version_id,
        params=kept,
        outcome=repo.SlotOutcome(end.slot, end.state, end.reason),
        engine_version=engine_version,
    ).id


def _store(
    ctx: JobContext, outcomes: Sequence[_Outcome], engine_version: str, params: UnderstandParams
) -> None:
    """Every slot in one transaction: the score files first, the files it replaced last."""
    written = _Written()
    try:
        tables = {o.step: _write_table(ctx, o.found, written) for o in outcomes if o.found}
        with ctx.session() as db:
            for outcome in outcomes:
                run_id = _start_run(db, ctx, outcome, engine_version, params)
                written.run_ids.append(run_id)
                _write_slot(db, ctx, outcome, run_id, tables.get(outcome.step), written)
    except BaseException as exc:
        committed = _was_committed(ctx, written.run_ids)
        if committed is False:
            remove_files(ctx.store, written.new_files)
        if not (committed and isinstance(exc, SQLAlchemyError)):
            raise
        log.warning("job %s: the results are stored, the commit's answer was lost", ctx.public_id)
    remove_files(ctx.store, written.replaced)


def _write_table(ctx: JobContext, found: Found, written: _Written) -> StoredScores | None:
    table = found.scores
    if table is None:
        return None
    stored = write_scores(
        ctx.store,
        ctx.require_recording().public_id,
        ctx.scratch,
        labels=table.labels,
        start_s=table.start_s,
        window_s=table.window_s,
        encoding=pb.TableEncoding.Name(table.encoding).removeprefix("TABLE_ENCODING_").lower(),
        values=table.values,
    )
    written.new_files.append(stored.storage_key)
    return stored


def _write_slot(
    db: Session,
    ctx: JobContext,
    outcome: _Outcome,
    run_id: int,
    table: StoredScores | None,
    written: _Written,
) -> None:
    if outcome.found is None:
        repo.fail_run(db, run_id)
        return
    owner = {
        "recording_id": ctx.require_recording().id,
        "run_id": run_id,
        "source": Source.model,
    }
    repo.add_annotations(db, [{**row, **owner} for row in outcome.found.rows])
    if table is not None:
        run_scores.add(db, run_id, table)
    written.replaced += repo.make_current(db, run_id)


def _was_committed(ctx: JobContext, run_ids: Sequence[int]) -> bool | None:
    """Whether the transaction with these runs is in the database: a connection lost during the
    commit leaves that open. None when it cannot be told; the files then stay, because a file
    without a row costs space and a row without its file costs the result."""
    if not run_ids:
        return False
    try:
        with ctx.session() as db:
            return repo.run_exists(db, run_ids[0])
    except SQLAlchemyError:
        log.exception("job %s: whether its results are stored is unknown", ctx.public_id)
        return None


def _report(ctx: JobContext, outcomes: Sequence[_Outcome], notes: Sequence[str]) -> None:
    said: list[str] = []
    for o in outcomes:
        why = _WHY.get(o.end.reason or "", f"the engine says {o.end.reason}")
        if o.found is None:
            said.append(f"No {o.step} result: {why}.")
        elif o.end.reason is None:
            said.append(o.found.said)
        else:
            said.append(f"{o.found.said} Not complete: {why}.")
    ctx.summary = " ".join([*said, *notes])
    ctx.result = {
        "steps": {
            o.step: {
                "state": o.end.state,
                "reason": o.end.reason,
                "rows": len(o.found.rows) if o.found else 0,
            }
            for o in outcomes
        }
    }
    if all(o.found is None for o in outcomes):
        raise JobFailed(ctx.summary)
