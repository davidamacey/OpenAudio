"""Captions and questions (understanding plan 3.4, A10).

`caption` writes one caption per stretch of at most ASK_MAX_AUDIO_S, heard by the listen engine with
that stretch's events and transcript beside it. `ask` answers one question with the engine its job
kind names: `ask_audio` hears the audio (listen), `ask_text` reads the analysis only (read).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.analysis import ask_context, logic
from app.analysis.ask_context import Line, Material
from app.db.enums import AskEngine, JobKind, Layer, ModelTask, Source
from app.db.models import RecordingQuestion
from app.ml import catalog
from app.ml.runners.text_llm import TextLlmError
from app.ml.runtime import AudioLanguageModel
from app.repositories import analysis as repo
from app.repositories import quality as quality_repo
from app.repositories import questions as questions_repo
from app.repositories import speakers as speakers_repo
from app.schemas.understanding import AskParams
from app.services import ask as ask_service
from app.sound import audio as media_audio
from app.workers.context import JobContext, JobFailed, RecordingRef
from app.workers.handlers.analysis import finish_run, model_run

LISTEN_CONTEXT_CHARS = 4000  # beside the audio, the listen engine gets a short context
LAYERS = [Layer.transcript, Layer.event, Layer.emotion, Layer.language, Layer.caption]


def load_material(db: Session, rec: RecordingRef) -> Material:
    names = {s.id: s.display_name or s.local_label for s in speakers_repo.of_recording(db, rec.id)}
    material = Material(
        name=rec.name, duration_s=rec.duration_s or 0.0, speakers=sorted(set(names.values()))
    )
    for layer, a, b, label, conf, spk, _attrs in repo.layer_rows(db, rec.id, LAYERS):
        if not label:
            continue
        who = names.get(spk) if spk is not None else None
        if layer == Layer.transcript:
            material.transcript.append(Line(a, b, label, who))
        elif layer == Layer.event:
            material.events.append(Line(a, b, f"{label} ({conf or 0:.2f})"))
        elif layer == Layer.emotion:
            material.emotions.append(Line(a, b, label, who))
        elif layer == Layer.language:
            material.languages.append(Line(a, b, label))
        else:
            material.captions.append(Line(a, b, label))
    score = quality_repo.of(db, rec.id)
    if score is not None:
        parts = []
        if score.speech_mos is not None:
            parts.append(f"speech MOS {score.speech_mos:.1f} of 5")
        if score.aes_pq is not None:
            parts.append(f"production quality {score.aes_pq:.1f} of 10")
        material.quality = ", ".join(parts) or None
    return material


def _require_listen(ctx: JobContext) -> None:
    """A job queued before setup switched the listen model off must not load it beside the audio engine."""
    if why := ask_service.listen_off_reason(ctx.settings):
        raise JobFailed(why)


def run_caption(ctx: JobContext) -> None:
    _require_listen(ctx)
    rec = ctx.require_recording()
    path = ctx.canonical_path()
    chunk_s = ctx.settings.ask_max_audio_s
    spans = logic.windows(rec.duration_s or 0.0, chunk_s, chunk_s)
    with ctx.session() as db:
        material = load_material(db, rec)
    with model_run(ctx, ModelTask.captioning, catalog.VOXTRAL_KEY, {"chunk_s": chunk_s}) as (
        runner,
        run_id,
    ):
        assert isinstance(runner, AudioLanguageModel)
        rows: list[dict[str, Any]] = []
        for i, span in enumerate(spans):
            if span.end_s - span.start_s < 1.0:
                continue
            context = ask_context.build(
                material, LISTEN_CONTEXT_CHARS, start_s=span.start_s, end_s=span.end_s
            )
            audio = media_audio.read_mono(path, runner.sample_rate, span.start_s, span.end_s)
            text = runner.generate(audio, ask_context.CAPTION_PROMPT, context)
            if text:
                rows.append(
                    {
                        "recording_id": rec.id,
                        "layer": Layer.caption,
                        "run_id": run_id,
                        "source": Source.model,
                        "start_s": span.start_s,
                        "end_s": span.end_s,
                        "label": text,
                        "attrs": {"label": ask_context.LISTEN_LABEL},
                    }
                )
            ctx.progress(i / max(1, len(spans)))
        finish_run(ctx, run_id, lambda db: repo.add_annotations(db, rows))
    first = rows[0]["label"] if rows else ""
    ctx.summary = f"{ask_context.LISTEN_LABEL}: {first}" if first else "No caption was written."
    ctx.result = {"captions": len(rows)}


def _question(ctx: JobContext, params: AskParams, engine: AskEngine) -> int:
    """The question row this job answers: the UI's, or one made now (a /v1 ask)."""
    rec = ctx.require_recording()
    with ctx.session() as db:
        if params.question_id is not None:
            row = questions_repo.by_public_id(db, params.question_id)
            if row is None:
                raise JobFailed("the question was deleted")
            return row.id
        made = questions_repo.create(
            db,
            recording_id=rec.id,
            engine=engine,
            question=params.question,
            start_s=params.start_s,
            end_s=params.end_s,
            job_id=ctx.job_id,
        )
        return made.id


def run_ask(ctx: JobContext) -> None:
    params = AskParams.model_validate(ctx.params)
    rec = ctx.require_recording()
    engine = AskEngine.listen if ctx.kind == JobKind.ask_audio else AskEngine.read
    if engine == AskEngine.listen:
        _require_listen(ctx)
    question_id = _question(ctx, params, engine)
    with ctx.session() as db:
        material = load_material(db, rec)
    start = params.start_s
    end = params.end_s
    if engine == AskEngine.listen:
        key = ask_service.listen_key(ctx.settings)
        assert key is not None, "asked above"
        lo, hi = start or 0.0, end if end is not None else (rec.duration_s or 0.0)
        if hi - lo > ctx.settings.ask_max_audio_s + 0.05:
            raise JobFailed(
                f"the listen engine hears at most {ctx.settings.ask_max_audio_s:.0f} s; ask about a "
                "shorter range"
            )
        context = ask_context.build(material, LISTEN_CONTEXT_CHARS, start_s=start, end_s=end)
        label = ask_context.LISTEN_LABEL
    else:
        key = catalog.TEXT_LLM_KEY
        context = ask_context.build(
            material, ctx.settings.text_llm_max_context_chars, start_s=start, end_s=end
        )
        label = ask_context.READ_LABEL
    ctx.progress(0.1, force=True)
    try:
        with catalog.registry().use(key) as runner:
            assert isinstance(runner, AudioLanguageModel)
            audio = None
            if engine == AskEngine.listen:
                audio = media_audio.read_mono(
                    ctx.canonical_path(), runner.sample_rate, start or 0.0, end
                )
            answer = runner.generate(audio, params.question, context)
            revision = runner.revision
            model_key = runner.key if engine == AskEngine.listen else f"{runner.key}:{revision}"
    except TextLlmError as exc:
        raise JobFailed(str(exc)) from exc
    with ctx.session() as db:
        mv = repo.model_version_id(db, model_key, revision, ModelTask.captioning, runner.licence)
        row = db.get(RecordingQuestion, question_id)
        if row is not None:
            row.answer = answer
            row.model_version_id = mv
    ctx.summary = f"{label}: {answer}"
    ctx.result = {"engine": engine.value, "label": label, "answer": answer, "model": model_key}
