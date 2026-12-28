"""The rows of one engine job (`understand`): a run for every step, all in the caller's transaction, and the
job's words for them."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Final

from sqlalchemy.orm import Session

from app.analysis import logic, voice
from app.db.enums import Layer, ModelTask, Source
from app.engine.analysis_result import Found, SlotEnd
from app.engine.reasons import NO_SPEAKERS, ONE_LANGUAGE, in_words, notice_in_words
from app.engine.speech_result import Notice
from app.jobs.params import UnderstandParams
from app.ml.runtime import Span
from app.repositories import analysis as repo
from app.repositories import quality as quality_repo
from app.repositories import run_scores
from app.repositories import speakers as speakers_repo
from app.schemas.recordings import EngineStep
from app.storage.scores import StoredScores
from app.workers.context import JobContext
from app.workers.handlers.speech_write import (
    SPEAKER_BY_WORD,
    settle_speakers,
    write_diarization,
    write_transcript,
)
from app.workers.storing import Files

_TASKS: Final[dict[EngineStep, ModelTask]] = {
    "diarization": ModelTask.diarization,
    "transcription": ModelTask.transcription,
    "events": ModelTask.events,
    "emotion": ModelTask.emotion,
    "language": ModelTask.language,
    "voice": ModelTask.voice,
    "noise": ModelTask.noise,
    "sound_quality": ModelTask.sound_quality,
}


@dataclass(frozen=True)
class Outcome:
    step: EngineStep
    end: SlotEnd
    found: Found | None = None  # None: the step has no result
    table: StoredScores | None = None  # its scores, once they are a file
    kept: bool = False  # whether it is the recording's current result now

    def failed(self, reason: str) -> Outcome:
        end = replace(self.end, state="failed", reason=reason)
        return Outcome(self.step, end)


@dataclass
class Written(Files):
    """What a transaction has put down so far."""

    notices: list[Notice] = field(default_factory=list)


def write(
    db: Session,
    ctx: JobContext,
    outcomes: Sequence[Outcome],
    engine_version: str,
    params: UnderstandParams,
    written: Written,
) -> list[Outcome]:
    """The rows of every step, in the order of `ENGINE_STEPS`: the transcript and the moods point at the
    speakers. The recording is locked before anything of it is read, so the turns are those of now and
    their speakers stay until this is committed."""
    recording_id = ctx.require_recording().id
    repo.lock_recording(db, recording_id)
    speakers: dict[str, int] | None = None  # the engine's label -> who it is, once they are written
    stored = []
    for outcome in outcomes:
        # Before its own run is there. Only a whole result may replace a whole one.
        keep = outcome.found is not None and (
            outcome.end.state == "done" or not _has_whole_result(db, recording_id, outcome.step)
        )
        run_id = _start_run(db, ctx, outcome, engine_version, params, by_word=speakers is not None)
        if keep:
            assert outcome.found is not None
            if outcome.found.speakers is not None:
                now = write_diarization(db, recording_id, run_id, outcome.found.speakers)
                written.unused += repo.make_current(db, run_id)
                settle_speakers(db, now)
                written.notices += now.notices
                speakers = now.ids
            elif outcome.found.transcript is not None:
                write_transcript(db, recording_id, run_id, outcome.found.transcript, speakers)
                written.unused += repo.make_current(db, run_id)
            else:
                _write_slot(db, ctx, outcome, run_id, written)
        else:
            repo.fail_run(db, run_id)
            if outcome.table is not None:
                written.unused.append(outcome.table.storage_key)
        stored.append(replace(outcome, kept=keep))
    return stored


def _has_whole_result(db: Session, recording_id: int, step: EngineStep) -> bool:
    if not repo.has_complete_run(db, recording_id, _TASKS[step]):
        return False
    # New speakers start without the measures of the ones before, whose run is still the current one.
    return step != "voice" or any(
        s.voice_stats for s in speakers_repo.of_recording(db, recording_id)
    )


def _start_run(
    db: Session,
    ctx: JobContext,
    outcome: Outcome,
    engine_version: str,
    params: UnderstandParams,
    *,
    by_word: bool,
) -> int:
    """The run of one step; the only place that names how the engine ended it."""
    end, kind = outcome.end, _TASKS[outcome.step]
    version_id = None
    if end.model is not None:
        version_id = repo.model_version_id(
            db,
            end.model.id,
            # Measured without a model: its rules are what can change.
            end.model.revision or end.model.rules_version,
            kind,
            end.model.licence,
            end.model.licence_use or None,
        )
    kept = dict(outcome.found.params) if outcome.found is not None else {}
    if outcome.step == "events":
        # Null: the engine had its own for each sound.
        kept["event_threshold"] = params.options.event_threshold
    if outcome.step == "transcription":
        kept |= {
            "asked_language": params.options.language,
            "vad_threshold": params.options.vad_threshold,
            SPEAKER_BY_WORD: by_word,
        }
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
    outcome: Outcome,
    run_id: int,
    written: Written,
) -> None:
    assert outcome.found is not None
    recording_id = ctx.require_recording().id
    owner = {
        "recording_id": recording_id,
        "run_id": run_id,
        "source": Source.model,
    }
    rows: list[dict[str, Any]] = [{**row, **owner} for row in outcome.found.rows]
    if outcome.step == "emotion":
        who = _whose(db, recording_id, [Span(row["start_s"], row["end_s"]) for row in rows])
        for row, speaker_id in zip(rows, who, strict=True):
            row["speaker_id"] = speaker_id
    repo.add_annotations(db, rows)
    if outcome.found.voices is not None and not _write_voices(
        db, recording_id, outcome.found.voices, outcome.found.params["rules_version"]
    ):
        written.notices.append(Notice(NO_SPEAKERS))
    if outcome.found.quality is not None:
        quality_repo.upsert_sound(db, recording_id, outcome.found.quality)
    if outcome.table is not None:
        run_scores.add(db, run_id, outcome.table)
    written.unused += repo.make_current(db, run_id)


def _whose(db: Session, recording_id: int, spans: Sequence[Span]) -> list[int | None]:
    """The speaker of each span, by the turns of now; a turn a person made or edited decides."""
    alone = [(span, ()) for span in spans]
    who = logic.by_turns(alone, repo.turns_of_current(db, recording_id, Layer.speaker))
    who = logic.by_hand_first(alone, who, repo.turns_by_hand(db, recording_id))
    return [speaker_id for speaker_id, _ in who]


def _write_voices(
    db: Session,
    recording_id: int,
    voices: Sequence[tuple[Span, voice.Measurement]],
    rules_version: str,
) -> bool:
    """The summary of every speaker, and none for one without a measured turn: what an earlier run said of
    him is not this run's. False when turns were measured and none is a speaker's."""
    parts: dict[int, list[voice.Measurement]] = defaultdict(list)
    whose = _whose(db, recording_id, [span for span, _ in voices])
    for speaker_id, (_, measured) in zip(whose, voices, strict=True):
        if speaker_id is not None:
            parts[speaker_id].append(measured)
    made_by = {"source": "engine", "rules_version": rules_version or None}
    for speaker in speakers_repo.of_recording(db, recording_id):
        mine = parts.get(speaker.id)
        speaker.voice_stats = {**voice.summarize(mine).as_dict(), **made_by} if mine else None
    db.flush()
    return bool(parts) or not voices


def languages_heard(outcomes: Sequence[Outcome]) -> list[Notice]:
    """That a transcript in one language is of a recording with several."""
    found = {o.step: o.found for o in outcomes if o.found is not None}
    if "transcription" not in found or "language" not in found:
        return []
    heard = sorted({row["label"] for row in found["language"].rows})
    return [Notice(ONE_LANGUAGE, ", ".join(heard))] if len(heard) > 1 else []


def describe(
    outcomes: Sequence[Outcome], notes: Sequence[str], notices: Sequence[Notice]
) -> tuple[str, dict[str, Any]]:
    """The job's summary and result. A notice is a sentence in the one and a code in the other."""
    said = [_sentence(o) for o in outcomes]
    steps = {
        o.step: {
            "state": o.end.state,
            "reason": o.end.reason,
            "kept": o.kept,
            "rows": o.found.count if o.found is not None and o.kept else 0,
        }
        for o in outcomes
    }
    told = [notice_in_words(n.code, n.detail) for n in notices]
    result = {"steps": steps, "notices": [{"code": n.code, "detail": n.detail} for n in notices]}
    return " ".join([*said, *notes, *told]), result


def _sentence(o: Outcome) -> str:
    why, step = in_words(o.end.reason or ""), o.step.replace("_", " ")
    if o.found is None:
        return f"No {step} result: {why}."
    if not o.kept:
        return f"The new {step} result is not complete, so the earlier one stays: {why}."
    return o.found.said if o.end.reason is None else f"{o.found.said} Not complete: {why}."
