"""Noise removal and separation, each one call to the audio engine over the whole file or a range of it. What
it makes becomes child recordings, in one transaction with the run that says how they were made."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy.orm import Session

from app.db.enums import Derivation, ModelTask, RequestedVia
from app.engine import media_calls
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient, sound_clients
from app.engine.errors import EngineRefused
from app.engine.media_calls import FileMessage, Produced
from app.engine.reasons import NOT_DEPLOYED, off_in_words
from app.engine.routing import Route, sound_route
from app.jobs.params import CleanParams, SeparateParams
from app.repositories import analysis as repo
from app.repositories import quality as quality_repo
from app.schemas.recordings import AnalysisStep, SeparateRequest
from app.sound import audio as media_audio
from app.sound import ffmpeg
from app.workers.context import JobContext, JobFailed, NewChild, RecordingRef
from app.workers.engine_job import ANSWER_S, DEADLINE_S, engine_client, wait_is_over
from app.workers.storing import Files, files_with_rows, store_child, stored_before

TRUE_PEAK_CEILING_DBTP: Final = -1.0
WRITING: Final = 0.95  # progress when the engine is done and nothing is stored

type OnTick = Callable[[], None]
type Call = Callable[[EngineClient, OnTick], AbstractContextManager[Iterator[Any]]]


@dataclass(frozen=True)
class _Answer:
    files: dict[int, Produced]
    engine_version: str


def loudness_gain(integrated: float | None, true_peak: float | None, target: float) -> float:
    """Gain in dB to reach `target` LUFS without the true peak passing -1 dBTP."""
    if integrated is None:
        return 0.0
    gain = target - integrated
    if true_peak is not None:
        gain = min(gain, TRUE_PEAK_CEILING_DBTP - true_peak)
    return gain


def run_clean(ctx: JobContext) -> None:
    if stored_before(ctx):
        return
    params = CleanParams.model_validate(ctx.params)
    rec = ctx.require_recording()
    request = media_calls.denoise_request(
        params, recording_id=rec.public_id, key=rec.file_key(), deadline_s=DEADLINE_S
    )
    answer = _ask(
        ctx,
        ModelTask.enhance,
        lambda client, tick: client.denoise(request, on_tick=tick, timeout_s=DEADLINE_S + ANSWER_S),
        frozenset({pb.AUDIO_PART_TARGET}),
    )
    made = answer.files[pb.AUDIO_PART_TARGET]
    cleaned, note = made.path, ""
    if params.normalize_lufs is not None:
        loud = ffmpeg.loudness(cleaned)
        gain = loudness_gain(loud.integrated_lufs, loud.true_peak_dbtp, params.normalize_lufs)
        cleaned = ctx.scratch / "normalised.flac"
        media_audio.apply_gain(made.path, cleaned, gain)
        note = f", loudness moved {gain:+.1f} dB toward {params.normalize_lufs:.0f} LUFS"
    child = ctx.new_child(cleaned, name=f"{rec.name} (cleaned)", derivation=Derivation.cleaned)
    asked = {
        "strength": params.strength,
        "normalize_lufs": params.normalize_lufs,
        "score_quality": params.score_quality,
    }

    def stored(db: Session, children: Sequence[RecordingRef]) -> None:
        if params.score_quality:
            _queue_quality(db, children[0].id, rec.id)
        ctx.summary = f"Cleaned {rec.name!r} at strength {params.strength:.2f}{note}."
        ctx.result = {"recording_id": str(children[0].public_id)}

    _store(ctx, ModelTask.enhance, answer, made, asked, [child], stored)


def _queue_quality(db: Session, child_id: int, parent_id: int) -> None:
    """Score the cleaned audio, and the original where it has no score yet, so the two compare. The sound
    is rated too when the settings have it among the steps of an upload."""
    from app.services import analysis_defaults, engine_steps
    from app.services.work import queue_steps

    chosen = set(analysis_defaults.load(db).steps) & engine_steps.on_engine()
    rates = "sound_quality" in chosen - analysis_defaults.switched_off(db)
    also: list[AnalysisStep] = ["sound_quality"] if rates else []
    queue_steps(db, child_id, ["quality", *also], via=RequestedVia.ui)
    before = quality_repo.of(db, parent_id)
    missing: list[AnalysisStep] = []
    if before is None or before.scorer is None:
        missing.append("quality")
    if before is None or before.aes_pq is None:
        missing += also
    if missing:
        queue_steps(db, parent_id, missing, via=RequestedVia.ui)


def run_separate(ctx: JobContext) -> None:
    if stored_before(ctx):
        return
    params = SeparateParams.model_validate(ctx.params)
    rec = ctx.require_recording()
    request = media_calls.separate_request(
        params,
        recording_id=rec.public_id,
        key=rec.file_key(),
        duration_s=rec.duration_s,
        deadline_s=DEADLINE_S,
    )
    parts = [pb.AUDIO_PART_TARGET] + [pb.AUDIO_PART_RESIDUAL] * params.keep_residual
    answer = _ask(
        ctx,
        ModelTask.separation,
        lambda client, tick: client.separate(
            request, on_tick=tick, timeout_s=DEADLINE_S + ANSWER_S
        ),
        frozenset(parts),
        finding_spans=params.find_spans == "on",
    )
    made = answer.files[pb.AUDIO_PART_TARGET]
    span = _span_in_words(params, rec)
    named = {
        pb.AUDIO_PART_TARGET: (f"{rec.name}: {params.prompt}{span}", Derivation.stem),
        pb.AUDIO_PART_RESIDUAL: (
            f"{rec.name}: without {params.prompt}{span}",
            Derivation.residual,
        ),
    }
    children = [
        ctx.new_child(answer.files[part].path, name=named[part][0], derivation=named[part][1])
        for part in parts
    ]
    asked = {
        **params.model_dump(mode="json", include=set(SeparateRequest.model_fields)),
        # What ran, which is not always what was asked for.
        "preset": made.preset,
        "seed": made.seed,
        "watermark": made.watermark or None,
    }

    def stored(_db: Session, children: Sequence[RecordingRef]) -> None:
        ctx.summary = f"Separated {params.prompt!r} from {rec.name!r}{span}."
        ids = [str(child.public_id) for child in children]
        ctx.result = dict(zip(("stem_id", "residual_id"), ids, strict=False))

    _store(ctx, ModelTask.separation, answer, made, asked, children, stored)


def _span_in_words(params: SeparateRequest, rec: RecordingRef) -> str:
    if params.start_s is None and params.end_s is None:
        return ""
    end = params.end_s if params.end_s is not None else (rec.duration_s or 0.0)
    return f" {params.start_s or 0.0:.1f}-{end:.1f} s"


def _ask(
    ctx: JobContext,
    task: ModelTask,
    call: Call,
    parts: frozenset[int],
    *,
    finding_spans: bool = False,
) -> _Answer:
    """The files of one call, whole and checked, in the job's folder. Leaving early, as a cancel does, ends
    the engine's work."""
    if not ctx.settings.has_sound_engine:
        raise JobFailed(off_in_words(task, NOT_DEPLOYED))
    done = 0.0

    def tick(fraction: float) -> None:
        nonlocal done
        done = max(done, WRITING * min(1.0, fraction))

    def route() -> Route[EngineClient]:
        return sound_route(task, sound_clients(), EngineClient.capacity)

    with engine_client(ctx, route) as found:
        if found.off is not None:
            raise JobFailed(off_in_words(task, found.off.reason))
        try:
            with call(found.engine, lambda: ctx.progress(done)) as messages:
                files = media_calls.receive(_begun(ctx, messages), ctx.scratch, tick, parts)
        except EngineRefused as exc:
            why_not = media_calls.refusal_in_words(exc, finding_spans=finding_spans)
            raise JobFailed(why_not) from exc
    ctx.progress(WRITING, force=True)
    return _Answer(files, found.capacity.engine_version)


def _begun(ctx: JobContext, messages: Iterable[FileMessage]) -> Iterator[FileMessage]:
    for i, message in enumerate(messages):
        if i == 0:
            wait_is_over(ctx)
        yield message


def _store(
    ctx: JobContext,
    task: ModelTask,
    answer: _Answer,
    made: Produced,
    asked: dict[str, Any],
    children: Sequence[NewChild],
    stored: Callable[[Session, Sequence[RecordingRef]], None],
) -> None:
    """The children and the run in one transaction, and the job's words for them, which `stored` sets."""
    files = Files()
    recording_id = ctx.require_recording().id
    with files_with_rows(ctx, files) as transaction:
        for child in children:
            store_child(ctx, child, files)
        with transaction() as db:
            job = ctx.lock_running(db)
            if repo.job_has_runs(db, ctx.job_id):  # another try was faster
                ctx.summary, ctx.result = job.summary, job.result
                files.unused += files.new_files
                return
            repo.lock_recording(db, recording_id)
            model = made.model
            run = repo.start_run(
                db,
                recording_id=recording_id,
                job_id=ctx.job_id,
                kind=task,
                model_version_id=repo.model_version_id(
                    db, model.id, model.revision, task, model.license, model.licence_use or None
                ),
                params={**asked, "device": model.device, "precision": model.precision},
                engine_version=answer.engine_version,
            )
            refs = [ctx.add_child_recording(db, c, derived_by_run_id=run.id) for c in children]
            files.unused += repo.make_current(db, run.id)
            stored(db, refs)
            job.summary, job.result = ctx.summary, ctx.result
