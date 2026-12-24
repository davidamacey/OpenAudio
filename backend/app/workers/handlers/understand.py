"""Several analysis steps in one engine job (`understand`): the engine reads the recording once, and
everything it found is written in one transaction, one run per step.

No database session is open while the engine works, which can take hours: speakers may be merged, turns
edited and the job cancelled meanwhile, so what is written is worked out again under the locks of the job
and the recording. A step without a result, or with a part of one, leaves a complete one in place, and its
own run says why.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Final

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.analysis import logic
from app.db.enums import Layer, ModelTask, Source
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import MAX_WINDOWS, TurnWindow, build_request, turn_windows
from app.engine.analysis_result import (
    MALFORMED,
    NO_REPORT,
    Found,
    SlotEnd,
    read_slot,
    slot_ends,
)
from app.engine.client import EngineClient, get_client
from app.jobs.params import ENGINE_STEPS, NEEDS_SPEECH, UnderstandParams
from app.ml.runtime import Span
from app.repositories import analysis as repo
from app.repositories import run_scores
from app.schemas.recordings import EngineStep
from app.storage.base import remove_files
from app.storage.scores import StoredScores, write_scores
from app.workers.context import JobContext, JobFailed
from app.workers.engine_job import engine_client
from app.workers.handlers.measures import speech_turns

log = logging.getLogger(__name__)

# The engine returns what is done by its deadline; this side waits a little longer for that answer.
# Both end before the reaper takes the job for lost (`tasks.reap_stale_jobs`).
DEADLINE_S: Final = 5 * 3600
ANSWER_S: Final = 300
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
    # Ours.
    MALFORMED: "the engine's answer for it could not be read",
    NO_REPORT: "the engine did not say how it ended",
}


@dataclass(frozen=True)
class _Outcome:
    step: EngineStep
    end: SlotEnd
    found: Found | None = None  # None: the slot has no result
    table: StoredScores | None = None  # its scores, once they are a file
    kept: bool = False  # whether it is the recording's current result now

    def failed(self, reason: str) -> _Outcome:
        end = replace(self.end, state="failed", reason=reason)
        return _Outcome(self.step, end)


@dataclass
class _Written:
    """What a transaction has put down so far; decides which files go, whether it fails or not."""

    new_files: list[str] = field(default_factory=list)
    unused: list[str] = field(default_factory=list)  # without a row once it is committed


def run_understand(ctx: JobContext) -> None:
    if _stored_before(ctx):
        return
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
    with engine_client(get_client) as client:
        outcomes, engine_version = _ask(ctx, client, params, steps, windows)
    _store(ctx, outcomes, engine_version, params, notes)
    _need_a_result(ctx)


def _stored_before(ctx: JobContext) -> bool:
    """Whether an earlier try wrote the results and its worker died before it could say so. The engine is
    not asked again: it may be gone, and they are there."""
    with ctx.session() as db:
        job = ctx.lock_running(db)
        if not repo.job_has_runs(db, ctx.job_id):
            return False
        ctx.summary, ctx.result = job.summary, job.result
    _need_a_result(ctx)
    return True


def _need_a_result(ctx: JobContext) -> None:
    if not any(s["state"] in ("done", "partial") for s in ctx.result["steps"].values()):
        raise JobFailed(ctx.summary or "no step has a result")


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
        if step in asked:
            end = ends.get(slot, SlotEnd(slot, "failed", NO_REPORT))
        else:
            end = SlotEnd(slot, "skipped", "not_offered")
        outcomes.append(_read(ctx, _Outcome(step, end), result.analysis, windows))
    return outcomes, result.provenance.engine_version or client.capacity().engine_version


def _read(
    ctx: JobContext, outcome: _Outcome, analysis: pb.Analysis, windows: Sequence[TurnWindow]
) -> _Outcome:
    if not outcome.end.has_result:
        return outcome
    try:
        return replace(outcome, found=read_slot(outcome.end, analysis, windows))
    except ValueError as exc:
        log.warning("job %s: the result for %s is malformed: %s", ctx.public_id, outcome.step, exc)
        return outcome.failed(MALFORMED)


def _store(
    ctx: JobContext,
    outcomes: Sequence[_Outcome],
    engine_version: str,
    params: UnderstandParams,
    notes: Sequence[str],
) -> None:
    """Every slot in one transaction, and the job's words for it: the score files first, the files it
    replaced last."""
    written = _Written()
    transaction: str | None = None
    try:
        ready = [_with_table(ctx, o, written) for o in outcomes]
        with ctx.session() as db:
            transaction = repo.transaction_id(db)
            job = ctx.lock_running(db)
            if repo.job_has_runs(db, ctx.job_id):  # another try was faster
                ctx.summary, ctx.result = job.summary, job.result
                written.unused += written.new_files
            else:
                stored = _write(db, ctx, ready, engine_version, params, written)
                ctx.summary, ctx.result = _describe(stored, notes)
                job.summary, job.result = ctx.summary, ctx.result
    except BaseException as exc:
        committed = _was_committed(ctx, transaction)
        if committed is False:
            remove_files(ctx.store, written.new_files)
        if not (committed and isinstance(exc, SQLAlchemyError)):
            raise
        log.warning("job %s: the results are stored, the commit's answer was lost", ctx.public_id)
    remove_files(ctx.store, written.unused)


def _with_table(ctx: JobContext, outcome: _Outcome, written: _Written) -> _Outcome:
    """The outcome with its scores in a file; as failed when their table is not whole."""
    table = outcome.found.scores if outcome.found is not None else None
    if table is None:
        return outcome
    try:
        stored = write_scores(
            ctx.store,
            ctx.require_recording().public_id,
            ctx.scratch,
            labels=table.labels,
            start_s=table.start_s,
            window_s=table.window_s,
            encoding=pb.TableEncoding.Name(table.encoding).removeprefix("TABLE_ENCODING_").lower(),
            values=table.values,
            label_index=table.label_index,
        )
    except ValueError as exc:
        log.warning("job %s: the scores of %s are malformed: %s", ctx.public_id, outcome.step, exc)
        return outcome.failed(MALFORMED)
    written.new_files.append(stored.storage_key)
    return replace(outcome, table=stored)


def _write(
    db: Session,
    ctx: JobContext,
    outcomes: Sequence[_Outcome],
    engine_version: str,
    params: UnderstandParams,
    written: _Written,
) -> list[_Outcome]:
    """The rows of every slot. The recording is locked before anything of it is read, so the turns are
    those of now and their speakers stay until this is committed."""
    recording_id = ctx.require_recording().id
    repo.lock_recording(db, recording_id)
    turns = repo.turns_of_current(db, recording_id, Layer.speaker)
    stored = []
    for outcome in outcomes:
        # Before its own run is there. Only a whole result may replace a whole one.
        keep = outcome.found is not None and (
            outcome.end.state == "done"
            or not repo.has_complete_run(db, recording_id, _TASKS[outcome.step])
        )
        run_id = _start_run(db, ctx, outcome, engine_version, params)
        if keep:
            _write_slot(db, ctx, outcome, run_id, turns, written)
        else:
            repo.fail_run(db, run_id)
            if outcome.table is not None:
                written.unused.append(outcome.table.storage_key)
        stored.append(replace(outcome, kept=keep))
    return stored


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


def _write_slot(
    db: Session,
    ctx: JobContext,
    outcome: _Outcome,
    run_id: int,
    turns: Sequence[tuple[float, float, int | None]],
    written: _Written,
) -> None:
    assert outcome.found is not None
    owner = {
        "recording_id": ctx.require_recording().id,
        "run_id": run_id,
        "source": Source.model,
    }
    rows: list[dict[str, Any]] = [{**row, **owner} for row in outcome.found.rows]
    if outcome.step == "emotion":
        spans = [Span(row["start_s"], row["end_s"]) for row in rows]
        for row, speaker_id in zip(rows, logic.assign_speakers(spans, turns), strict=True):
            row["speaker_id"] = speaker_id
    repo.add_annotations(db, rows)
    if outcome.table is not None:
        run_scores.add(db, run_id, outcome.table)
    written.unused += repo.make_current(db, run_id)


def _was_committed(ctx: JobContext, transaction: str | None) -> bool | None:
    """Whether the transaction is in the database: a connection lost during the commit leaves that open.
    None when it cannot be told; the files then stay, because a file without a row costs space and a row
    without its file costs the result."""
    if transaction is None:
        return False
    try:
        with ctx.session() as db:
            return repo.was_committed(db, transaction)
    except SQLAlchemyError:
        log.exception("job %s: whether its results are stored is unknown", ctx.public_id)
        return None


def _describe(outcomes: Sequence[_Outcome], notes: Sequence[str]) -> tuple[str, dict[str, Any]]:
    """The job's summary and result."""
    said = [_sentence(o) for o in outcomes]
    steps = {
        o.step: {
            "state": o.end.state,
            "reason": o.end.reason,
            "kept": o.kept,
            "rows": len(o.found.rows) if o.found is not None and o.kept else 0,
        }
        for o in outcomes
    }
    return " ".join([*said, *notes]), {"steps": steps}


def _sentence(o: _Outcome) -> str:
    why = _WHY.get(o.end.reason or "", f"the engine says {o.end.reason}")
    if o.found is None:
        return f"No {o.step} result: {why}."
    if not o.kept:
        return f"The new {o.step} result is not complete, so the earlier one stays: {why}."
    return o.found.said if o.end.reason is None else f"{o.found.said} Not complete: {why}."
