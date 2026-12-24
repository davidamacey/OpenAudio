"""Several analysis steps in one engine job (`understand`), speakers and transcript among them: the engine
reads the recording once, and everything it found is written in one transaction, one run per step.

No database session is open while the engine works, which can take hours: speakers may be merged, turns
edited and the job cancelled meanwhile, so what is written is worked out again under the locks of the job
and the recording. A step without a result, or with a part of one, leaves a complete one in place, and its
own run says why.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Final

from sqlalchemy.exc import SQLAlchemyError

from app.db.enums import JobStatus
from app.engine._gen import engine_pb2 as pb
from app.engine.analysis_request import MAX_WINDOWS, TurnWindow, build_request, turn_windows
from app.engine.analysis_result import (
    MALFORMED,
    NO_REPORT,
    SlotEnd,
    read_slot,
    score_declaration,
    slot_ends,
)
from app.engine.capability import SPEECH, feature, slots_off
from app.engine.client import EngineClient, get_client
from app.engine.reasons import NO_TURNS, NOT_DEPLOYED, SPEAKER_COUNT, SWITCHED_OFF, UNREACHABLE
from app.engine.speech_result import Notice, notices, read_speakers, read_transcript, speech_spans
from app.engine.speech_result import done as speech_done
from app.jobs import flow
from app.jobs.params import ENGINE_STEPS, NEEDS_SPEECH, UnderstandParams
from app.repositories import analysis as repo
from app.schemas.recordings import EngineStep
from app.services import analysis_defaults
from app.storage.base import remove_files
from app.storage.scores import write_scores
from app.workers.context import JobContext, JobFailed
from app.workers.engine_job import EngineUnreachable, engine_client, wait_is_over
from app.workers.handlers.measures import speech_turns
from app.workers.handlers.understand_write import (
    Outcome,
    Written,
    describe,
    languages_heard,
    write,
)

log = logging.getLogger(__name__)

# The engine returns what is done by its deadline; this side waits a little longer for that answer.
# Both end before the reaper takes the job for lost (`tasks.reap_stale_jobs`).
DEADLINE_S: Final = 5 * 3600
ANSWER_S: Final = 300
# The version of a run that no engine answered; the table asks for one with every slot.
NO_ENGINE: Final = ""
WRITING: Final = 0.95  # progress when the engine is done and the rows are not
_STAGE: Final[dict[EngineStep, int]] = {
    "diarization": pb.PROGRESS_STAGE_DIARIZE,
    "transcription": pb.PROGRESS_STAGE_TRANSCRIBE,
}


def run_understand(ctx: JobContext) -> None:
    if _stored_before(ctx):
        return
    params = UnderstandParams.model_validate(ctx.params)
    asked: list[EngineStep] = [s for s in ENGINE_STEPS if s in params.steps]
    turns, looked = speech_turns(ctx)
    notes: list[str] = []
    if not SPEECH.keys() & set(asked):
        blind = [s for s in asked if s in NEEDS_SPEECH]
        if blind and not looked and not turns:
            raise JobFailed(
                f"{', '.join(blind)}: run speaker or speech detection first, to know where speech is"
            )
        # A recording without speech still has a background.
        silent = [] if turns else [s for s in blind if s != "noise"]
        notes = [f"No speech in this recording, so nothing for {s}." for s in silent]
        asked = [s for s in asked if s not in silent]
    if not asked:
        ctx.summary, ctx.result = " ".join(notes), {"steps": {}, "notices": []}
        return
    if ctx.settings.has_engine:
        try:
            with engine_client(ctx, get_client) as client:
                answer = _ask(ctx, client, params, asked, turns, looked)
        except EngineUnreachable as exc:
            answer = _Answer(_without_engine(asked, "failed", UNREACHABLE), notes=[f"{exc}."])
    else:
        answer = _Answer(_without_engine(asked, "skipped", NOT_DEPLOYED))
    answer.notes[:0] = notes
    _store(ctx, answer, params)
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
    states = {s["state"] for s in ctx.result["steps"].values()}
    if states & {"done", "partial"}:
        return
    why = ctx.summary or "no step has a result"
    if states != {"skipped"}:
        raise JobFailed(why)
    # Nothing went wrong: what the steps need is off.
    with ctx.session() as db:
        flow.lock_lineage(db, ctx.job_id)
        job = ctx.lock_running(db)
        flow.finish(db, job, JobStatus.skipped, error=why, summary=why, result=ctx.result)


@dataclass(frozen=True)
class _Answer:
    """What came of one question: the end of every step, and what the user is told beside it."""

    outcomes: list[Outcome]
    engine_version: str = NO_ENGINE
    notes: list[str] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)


def _ask(
    ctx: JobContext,
    client: EngineClient,
    params: UnderstandParams,
    steps: Sequence[EngineStep],
    turns: Sequence[tuple[float, float, int | None]],
    looked: bool,
) -> _Answer:
    """`turns`: the speech stored already; `looked`: whether any step has looked for it."""
    rec = ctx.require_recording()
    key = rec.original_key or rec.canonical_key
    if key is None:
        raise JobFailed(f"recording {rec.name!r} has no audio file")
    capacity = client.capacity()
    skipped = _skipped(ctx, capacity, steps)
    # Speakers found in this job are the ones its other steps speak of, not those stored before. A
    # transcript tells where speech is and not whose, so stored turns are better.
    finds = SPEECH.keys() & (set(steps) - skipped.keys())
    windows = [] if "diarization" in finds else turn_windows(turns)
    if not finds and not windows:
        for step in set(steps) & NEEDS_SPEECH - skipped.keys():
            # A recording known to have no speech still has a background.
            if step != "noise" or not looked:
                skipped[step] = SlotEnd(ENGINE_STEPS[step], "skipped", NO_TURNS)
    asked = [s for s in steps if s not in skipped]
    if not asked:
        return _Answer([Outcome(s, skipped[s]) for s in steps], capacity.engine_version)
    request = build_request(
        job_id=ctx.public_id,
        recording_id=rec.public_id,
        key=key,
        duration_s=rec.duration_s,
        slots=[ENGINE_STEPS[s] for s in asked],
        windows=windows,
        options=params.options,
        deadline_s=DEADLINE_S,
        offered=capacity.features,
    )
    progress = _Progress(asked)

    def on_event(event: pb.JobEvent) -> None:
        if event.HasField("accepted"):
            wait_is_over(ctx)
        if event.HasField("progress"):
            progress.at(event.progress)

    result = client.run_job(
        request,
        on_tick=lambda: ctx.progress(progress.done),
        timeout_s=DEADLINE_S + ANSWER_S,
        on_event=on_event,
    )
    ctx.progress(WRITING, force=True)
    ends = slot_ends(result.analysis)
    # The engine's own turns, when it was told of none.
    windows = windows or turn_windows(speech_spans(result))
    outcomes = []
    for step in steps:
        slot = ENGINE_STEPS[step]
        if step in skipped:
            outcomes.append(Outcome(step, skipped[step]))
        elif step in SPEECH:
            outcomes.append(_read_speech(ctx, step, result, by_speaker="diarization" in asked))
        else:
            end = ends.get(slot, SlotEnd(slot, "failed", NO_REPORT))
            outcomes.append(_read(ctx, Outcome(step, end), result.analysis, windows))
    notes = []
    if len(request.analysis.windows) == MAX_WINDOWS:
        notes.append(f"Only the {MAX_WINDOWS} longest pieces of speech were asked about.")
    return _Answer(
        outcomes,
        result.provenance.engine_version or capacity.engine_version,
        notes,
        _notices(params, outcomes, result.provenance),
    )


def _notices(
    params: UnderstandParams, outcomes: Sequence[Outcome], provenance: pb.Provenance
) -> list[Notice]:
    """What the job did other than asked, of the steps that have a result."""
    done = {o.step for o in outcomes if o.found is not None}
    said: list[Notice] = []
    options = params.options
    if "diarization" in done and (
        options.num_speakers or options.min_speakers or options.max_speakers
    ):
        said.append(Notice(SPEAKER_COUNT))
    if "transcription" in done:
        said += notices(provenance)
    return said + languages_heard(outcomes)


class _Progress:
    """How far the job is. Each of its stages counts from 0, and speech and sounds may run at once."""

    def __init__(self, steps: Sequence[EngineStep]) -> None:
        stages = {_STAGE.get(step, pb.PROGRESS_STAGE_ANALYSE) for step in steps}
        self._stages: dict[int, float] = dict.fromkeys(stages, 0.0)

    def at(self, progress: pb.Progress) -> None:
        if progress.stage in self._stages:
            before = self._stages[progress.stage]
            self._stages[progress.stage] = max(before, min(1.0, progress.fraction))

    @property
    def done(self) -> float:
        return WRITING * sum(self._stages.values()) / len(self._stages)


def _without_engine(steps: Sequence[EngineStep], state: str, reason: str) -> list[Outcome]:
    return [Outcome(s, SlotEnd(ENGINE_STEPS[s], state, reason)) for s in steps]


def _skipped(
    ctx: JobContext, capacity: pb.CapacityResponse, steps: Sequence[EngineStep]
) -> dict[EngineStep, SlotEnd]:
    """The steps the engine is not asked for, and why: the operator keeps them off, or the engine has no
    such feature now. No model of this app does them instead."""
    with ctx.session() as db:
        kept_off = analysis_defaults.switched_off(db)
    off = slots_off(capacity)
    found = {}
    for step in steps:
        slot = ENGINE_STEPS[step]
        if step in kept_off:
            found[step] = SlotEnd(slot, "skipped", SWITCHED_OFF)
        elif feature(slot) not in capacity.features:
            found[step] = SlotEnd(slot, "skipped", off[slot].reason)
    return found


def _read(
    ctx: JobContext, outcome: Outcome, analysis: pb.Analysis, windows: Sequence[TurnWindow]
) -> Outcome:
    if not outcome.end.has_result:
        return outcome
    try:
        return replace(outcome, found=read_slot(outcome.end, analysis, windows))
    except ValueError as exc:
        log.warning("job %s: the result for %s is malformed: %s", ctx.public_id, outcome.step, exc)
        return outcome.failed(MALFORMED)


def _read_speech(
    ctx: JobContext, step: EngineStep, result: pb.JobResult, *, by_speaker: bool
) -> Outcome:
    slot = ENGINE_STEPS[step]
    try:
        end = speech_done(slot, result.provenance)
        found = (
            read_speakers(result)
            if step == "diarization"
            else read_transcript(result, by_speaker=by_speaker)
        )
        return Outcome(step, end, found)
    except ValueError as exc:
        log.warning("job %s: the result for %s is malformed: %s", ctx.public_id, step, exc)
        return Outcome(step, SlotEnd(slot, "failed", MALFORMED))


def _store(ctx: JobContext, answer: _Answer, params: UnderstandParams) -> None:
    """Every step in one transaction, and the job's words for it: the score files first, the files it
    replaced last."""
    written = Written()
    transaction: str | None = None
    try:
        ready = [_with_table(ctx, o, written) for o in answer.outcomes]
        with ctx.session() as db:
            transaction = repo.transaction_id(db)
            job = ctx.lock_running(db)
            if repo.job_has_runs(db, ctx.job_id):  # another try was faster
                ctx.summary, ctx.result = job.summary, job.result
                written.unused += written.new_files
            else:
                stored = write(db, ctx, ready, answer.engine_version, params, written)
                ctx.summary, ctx.result = describe(
                    stored, answer.notes, [*answer.notices, *written.notices]
                )
                job.summary, job.result = ctx.summary, ctx.result
    except BaseException as exc:
        committed = _was_committed(ctx, transaction)
        if committed is False:
            remove_files(ctx.store, written.new_files)
        if not (committed and isinstance(exc, SQLAlchemyError)):
            raise
        log.warning("job %s: the results are stored, the commit's answer was lost", ctx.public_id)
    remove_files(ctx.store, written.unused)


def _with_table(ctx: JobContext, outcome: Outcome, written: Written) -> Outcome:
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
            declared=score_declaration(table),
        )
    except ValueError as exc:
        log.warning("job %s: the scores of %s are malformed: %s", ctx.public_id, outcome.step, exc)
        return outcome.failed(MALFORMED)
    written.new_files.append(stored.storage_key)
    return replace(outcome, table=stored)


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
