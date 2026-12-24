"""Noise removal and separation: the engine's files, and the recordings and the run made of them."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import grpc
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.hashing import sha256_file
from app.db.enums import Derivation, JobKind, JobStatus, ModelTask, RequestedVia, RunStatus
from app.db.models import (
    AnalysisRun,
    Collection,
    Job,
    JobOutput,
    ModelVersion,
    Recording,
    RunScores,
)
from app.engine._gen import engine_pb2 as pb
from app.jobs import flow
from app.repositories import analysis as repo
from app.repositories import recordings as rec_repo
from app.services import views
from app.sound import audio as media_audio
from app.sound.ffmpeg import Loudness
from app.storage.local import LocalStorage
from app.workers.context import JobContext, execute
from app.workers.handlers import sound_tools
from app.workers.tasks import load_handler
from tests.db import factories
from tests.db.understand_job import files, run_it, runs
from tests.engine.fake_engine import FakeEngine, off, refuse
from tests.engine.media_samples import RESIDUAL, TARGET, cleaned, flac, separated

pytestmark = pytest.mark.db
Make = Callable[[], Session]
SOUND, REST = flac(0.1), flac(0.4)


@pytest.fixture
def db(committed: Make) -> Session:
    return committed()


@pytest.fixture(autouse=True)
def tools(ai: FakeEngine, sent: list) -> FakeEngine:
    ai.features = ["media.separate", "media.denoise"]
    ai.on("Separate", lambda *_: iter([*separated(TARGET, SOUND), *separated(RESIDUAL, REST)]))
    ai.on("Denoise", lambda *_: cleaned(SOUND))
    return ai


def original(db: Session, media: Path, **kw: Any) -> Recording:
    """An upload with its two files in the store."""
    rec = factories.recording(db, **kw)
    rec.original_key = f"recordings/{rec.public_id}/original.mp3"
    rec.canonical_key = f"recordings/{rec.public_id}/canonical.flac"
    db.commit()
    for key, data in ((rec.original_key, b"as it was uploaded"), (rec.canonical_key, flac())):
        path = media / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return rec


def job(db: Session, rec: Recording, kind: JobKind, **params: Any) -> Job:
    row = flow.create(db, kind, params, via=RequestedVia.ui, recording_id=rec.id)
    db.commit()
    return row


def separate(db: Session, rec: Recording, **params: Any) -> Job:
    return run_it(db, job(db, rec, JobKind.separation, **{"prompt": "a dog", **params}))


def children(db: Session, rec: Recording) -> list[Recording]:
    stmt = select(Recording).where(Recording.parent_id == rec.id).order_by(Recording.id)
    return list(db.scalars(stmt))


def asked(ai: FakeEngine, kind: type) -> list[Any]:
    return [r for r in ai.requests if isinstance(r, kind)]


def nothing_was_kept(db: Session, rec: Recording, media: Path, before: Sequence[Path]) -> None:
    assert children(db, rec) == [] and files(media) == list(before)
    assert db.scalars(select(AnalysisRun).where(AnalysisRun.recording_id == rec.id)).all() == []
    assert list(get_settings().scratch_dir.iterdir()) == []


def test_a_separation_makes_the_sound_and_the_rest(
    db: Session, tools: FakeEngine, media: Path
) -> None:
    rec = original(db, media, name="street")
    row = separate(db, rec, start_s=5, sound_spans=[{"start_s": 6, "end_s": 7}])
    assert row.status == JobStatus.succeeded, row.error
    stem, rest = children(db, rec)
    assert (stem.derivation, rest.derivation) == (Derivation.stem, Derivation.residual)
    assert stem.name == "street: a dog 5.0-60.0 s"
    assert rest.name == "street: without a dog 5.0-60.0 s"
    assert row.result == {"stem_id": str(stem.public_id), "residual_id": str(rest.public_id)}
    for child, data in ((stem, SOUND), (rest, REST)):
        assert (media / str(child.canonical_key)).read_bytes() == data, "stored as it came"
        assert (media / str(child.peaks_key)).is_file()
        assert child.source_sha256 == hashlib.sha256(data).hexdigest()
        assert (child.sample_rate, child.channels, child.duration_s) == (16000, 1, 0.5)
        assert child.size_bytes == len(data)
    outputs = db.scalars(select(JobOutput).where(JobOutput.job_id == row.id)).all()
    assert {o.recording_id for o in outputs} == {stem.id, rest.id}
    [request] = asked(tools, pb.SeparateRequest)
    assert request.source.scratch_path.endswith(str(rec.original_key)), "not a copy of ours"
    assert (request.span.start_s, request.span.end_s) == (5, 60)


def test_run_records_the_used_seed_and_model(db: Session, media: Path) -> None:
    rec = original(db, media)
    row = separate(db, rec, preset="best", seed=7)
    [run] = runs(db, rec, ModelTask.separation)
    assert run.is_current and run.status == RunStatus.succeeded and run.job_id == row.id
    assert run.engine_version == "0.8.0" and run.slot is None
    assert run.params == {
        "prompt": "a dog",
        "start_s": None,
        "end_s": None,
        "sound_spans": [],
        "find_spans": "auto",
        "keep_residual": True,
        "preset": "fast",
        "seed": 2**63 + 5,
        "watermark": "a1b2",
        "device": "cuda",
        "precision": "bf16",
    }
    model = db.get_one(ModelVersion, run.model_version_id)
    assert (model.model_key, model.revision, model.licence, model.licence_use) == (
        "sam-audio-small",
        "r7",
        "SAM-License",
        "custom-terms",
    )
    assert {c.derived_by_run_id for c in children(db, rec)} == {run.id}


def test_the_page_of_results_says_how_each_was_made(db: Session, media: Path) -> None:
    rec = original(db, media)
    row = separate(db, rec, seed=7)
    run_it(db, job(db, rec, JobKind.enhance, score_quality=False))
    alone, stem, rest, clean = views.recordings(db, [rec, *children(db, rec)])
    assert alone.made_by is None
    assert stem.made_by is not None and stem.made_by == rest.made_by
    assert (stem.made_by.job_id, stem.made_by.model) == (row.public_id, "sam-audio-small")
    assert (stem.made_by.licence, stem.made_by.licence_use) == ("SAM-License", "custom-terms")
    assert stem.made_by.separated is not None
    assert (stem.made_by.separated.prompt, stem.made_by.separated.watermark) == ("a dog", "a1b2")
    assert stem.made_by.separated.seed == str(2**63 + 5), "the one that ran"
    assert clean.made_by is not None and clean.made_by.separated is None
    db.delete(row)
    db.commit()
    made = views.recording(db, children(db, rec)[0]).made_by
    assert made is not None and made.job_id is None and made.model == "sam-audio-small"


def test_children_are_in_the_collections_of_their_parent(db: Session, media: Path) -> None:
    rec = original(db, media)
    pets, street = Collection(name="pets-47"), Collection(name="street-47")
    db.add_all([pets, street])
    db.flush()
    for collection in (pets, street):
        rec_repo.link_collection(db, collection.id, [rec.id])
    db.commit()
    separate(db, rec)
    for child in children(db, rec):
        assert set(rec_repo.collection_ids_of(db, child.id)) == {pets.id, street.id}


def test_without_the_rest_one_file_is_an_answer(
    db: Session, tools: FakeEngine, media: Path
) -> None:
    tools.on("Separate", lambda *_: iter(separated(TARGET, SOUND)))
    rec = original(db, media)
    row = separate(db, rec, keep_residual=False)
    [stem] = children(db, rec)
    assert row.result == {"stem_id": str(stem.public_id)}


def test_a_cleaned_recording_can_be_separated(db: Session, tools: FakeEngine, media: Path) -> None:
    rec = original(db, media)
    row = run_it(db, job(db, rec, JobKind.enhance, strength=0.5, score_quality=False))
    assert row.status == JobStatus.succeeded, row.error
    [child] = children(db, rec)
    assert child.derivation == Derivation.cleaned and child.original_key is None
    assert row.result == {"recording_id": str(child.public_id)}
    [request] = asked(tools, pb.DenoiseRequest)
    assert request.strength == 0.5 and request.source.scratch_path.endswith("original.mp3")
    [run] = runs(db, rec, ModelTask.enhance)
    assert run.params["device"] == "cpu" and run.params["strength"] == 0.5
    assert separate(db, child).status == JobStatus.succeeded
    [request] = asked(tools, pb.SeparateRequest)
    assert request.source.scratch_path.endswith(str(child.canonical_key))
    assert len(children(db, child)) == 2
    run_it(db, job(db, child, JobKind.enhance, score_quality=False))
    again = asked(tools, pb.DenoiseRequest)[-1]
    assert again.source.scratch_path.endswith(str(child.canonical_key))


def test_original_is_untouched(db: Session, media: Path) -> None:
    rec = original(db, media)
    before = {path: sha256_file(path) for path in files(media)}
    separate(db, rec)
    run_it(db, job(db, rec, JobKind.enhance, normalize_lufs=-16, score_quality=False))
    assert len(children(db, rec)) == 3
    assert {path: sha256_file(path) for path in before} == before


def test_loudness_is_moved_here(db: Session, media: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    loud = Loudness(integrated_lufs=-22.0, range_lu=1.0, true_peak_dbtp=-20.0)
    monkeypatch.setattr(sound_tools.ffmpeg, "loudness", lambda _path: loud)
    rec = original(db, media)
    row = run_it(db, job(db, rec, JobKind.enhance, normalize_lufs=-16, score_quality=False))
    [child] = children(db, rec)
    made = media_audio.read_mono(media / str(child.canonical_key), 16000)
    assert abs(made).max() == pytest.approx(0.1 * 10 ** (6 / 20), rel=0.01)
    assert "+6.0 dB toward -16 LUFS" in (row.summary or "")


def test_both_are_scored_with_the_child(db: Session, media: Path, sent: list) -> None:
    rec = original(db, media)
    row = run_it(db, job(db, rec, JobKind.enhance))
    [child] = children(db, rec)
    steps = db.scalars(select(Job).where(Job.kind == JobKind.quality, Job.id > row.id)).all()
    assert {s.recording_id for s in steps} == {rec.id, child.id}


def test_the_files_of_the_run_before_go_after_the_commit(db: Session, media: Path) -> None:
    rec = original(db, media)
    separate(db, rec)
    first = runs(db, rec, ModelTask.separation)[0]
    old = media / "recordings" / str(rec.public_id) / "scores" / "old.bin"
    old.parent.mkdir()
    old.write_bytes(b"x")
    db.add(
        RunScores(
            run_id=first.id,
            labels=["Dog"],
            window_s=1.0,
            rows=1,
            encoding="f32le",
            storage_key=str(old.relative_to(media)),
            sha256="0" * 64,
            size_bytes=12,
        )
    )
    db.commit()
    separate(db, rec)
    assert [r.is_current for r in runs(db, rec, ModelTask.separation)] == [False, True]
    assert not old.exists() and len(children(db, rec)) == 4, "what a run made stays"


# --- no whole answer --------------------------------------------------------------------------------


def _wrong_checksum() -> Iterator[Any]:
    messages = [*separated(TARGET, SOUND), *separated(RESIDUAL, REST)]
    messages[-1].sha256 = "0" * 64
    return iter(messages)


def _broken_off() -> Iterator[Any]:
    return iter([*separated(TARGET, SOUND), *separated(RESIDUAL, REST)[:-1]])


def _without_the_rest() -> Iterator[Any]:
    return iter(separated(TARGET, SOUND))


def _tried_until_it_fails(db: Session, row: Job) -> Job:
    for _ in range(get_settings().job_max_deliveries):
        assert row.status == JobStatus.queued
        run_it(db, row)
    return row


@pytest.mark.parametrize(
    ("answer", "why"),
    [(_broken_off, "before every file"), (_without_the_rest, "before every file")],
)
def test_stream_that_ends_early_makes_no_recording(
    db: Session, tools: FakeEngine, media: Path, answer: Any, why: str
) -> None:
    rec = original(db, media)
    before = files(media)
    tools.on("Separate", lambda *_: answer())
    row = _tried_until_it_fails(db, job(db, rec, JobKind.separation, prompt="a dog"))
    assert row.status == JobStatus.failed and why in (row.error or "")
    nothing_was_kept(db, rec, media, before)


def test_wrong_checksum_makes_no_recording(db: Session, tools: FakeEngine, media: Path) -> None:
    rec = original(db, media)
    before = files(media)
    tools.on("Separate", lambda *_: _wrong_checksum())
    row = _tried_until_it_fails(db, job(db, rec, JobKind.separation, prompt="a dog"))
    assert row.status == JobStatus.failed and "checksum" in (row.error or "")
    nothing_was_kept(db, rec, media, before)


def test_cancel_leaves_no_child_and_no_file(
    db: Session, tools: FakeEngine, media: Path, committed: Make
) -> None:
    rec = original(db, media)
    before = files(media)
    row = job(db, rec, JobKind.separation, prompt="a dog")
    halfway = threading.Event()

    def script(_request: Any, context: grpc.ServicerContext) -> Iterator[Any]:
        yield pb.SeparateResponse(fraction=0.5)
        yield separated(TARGET, SOUND)[0]
        halfway.set()
        tools.stream_ended.wait(30)

    tools.on("Separate", script)

    def cancel() -> None:
        assert halfway.wait(30)
        other = committed()
        flow.cancel(other, flow.lock_lineage(other, row.id) or row)
        other.commit()

    canceller = threading.Thread(target=cancel)
    canceller.start()
    run_it(db, row)
    canceller.join(30)
    assert row.status == JobStatus.cancelled
    assert tools.stream_ended.wait(10), "the engine hears of it"
    assert tools.cancelled_jobs == [], "it knows no job by this id"
    nothing_was_kept(db, rec, media, before)


def test_a_recording_that_was_deleted_meanwhile(
    db: Session, tools: FakeEngine, media: Path, committed: Make
) -> None:
    rec = original(db, media)
    row = job(db, rec, JobKind.separation, prompt="a dog")
    before, row_id, rec_id = files(media), row.id, rec.id

    def script(*_: Any) -> Iterator[Any]:
        yield from separated(TARGET, SOUND)
        other = committed()
        other.delete(other.get_one(Recording, rec_id))
        other.commit()
        yield from separated(RESIDUAL, REST)

    tools.on("Separate", script)
    execute(row_id, load_handler(JobKind.separation))
    db.expire_all()
    assert db.scalars(select(Recording).where(Recording.id >= rec_id)).all() == []
    assert files(media) == before


def test_children_and_run_are_one_transaction(
    db: Session, media: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """What fails at the last step takes all of it back, also the files."""
    rec = original(db, media)
    before = files(media)

    def fails(*_: Any) -> list[str]:
        raise ValueError("no such row")

    monkeypatch.setattr(repo, "make_current", fails)
    row = separate(db, rec)
    assert row.status == JobStatus.failed and "no such row" in (row.error or "")
    nothing_was_kept(db, rec, media, before)


def test_a_commit_whose_answer_was_lost_keeps_the_files(
    db: Session, media: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = original(db, media)
    plain = JobContext.session
    lost: list[bool] = []

    @contextmanager
    def session(self: JobContext) -> Iterator[Session]:
        with plain(self) as opened:
            yield opened
            mine = opened.scalars(select(Recording.id).where(Recording.parent_id == rec.id)).all()
            opened.commit()
        if mine and not lost:
            lost.append(True)
            raise OperationalError("COMMIT", {}, Exception("connection lost"))

    monkeypatch.setattr(JobContext, "session", session)
    row = separate(db, rec)
    assert lost and row.status == JobStatus.succeeded, row.error
    assert all((media / str(c.canonical_key)).is_file() for c in children(db, rec))


def test_a_worker_that_died_after_the_commit_is_not_asked_again(
    db: Session, tools: FakeEngine, media: Path
) -> None:
    rec = original(db, media)
    row = separate(db, rec)
    result, summary = dict(row.result), row.summary
    row.status, row.summary, row.result = JobStatus.queued, summary, result
    db.commit()
    run_it(db, row)
    assert row.status == JobStatus.succeeded
    assert (row.result, row.summary) == (result, summary)
    assert len(asked(tools, pb.SeparateRequest)) == 1 and len(children(db, rec)) == 2


# --- what the engine says of it ---------------------------------------------------------------------


def _refusing(*args: Any, **kw: Any) -> Any:
    def script(_request: Any, context: grpc.ServicerContext) -> Iterator[Any]:
        refuse(context, *args, **kw)
        yield

    return script


def test_busy_is_queued_again(db: Session, tools: FakeEngine, media: Path, sent: list) -> None:
    rec = original(db, media)
    before = files(media)
    busy = _refusing(grpc.StatusCode.RESOURCE_EXHAUSTED, "QUEUE_FULL", retry_after_s=15)
    tools.on("Separate", busy)
    row = separate(db, rec)
    assert row.status == JobStatus.queued and row.deliveries == 0
    assert row.params["waiting_for"].startswith("the engine is busy")
    assert sent[-1] == ("openaudio.separation", "engine", row.id)
    nothing_was_kept(db, rec, media, before)
    tools.on("Separate", lambda *_: iter([*separated(TARGET, SOUND), *separated(RESIDUAL, REST)]))
    run_it(db, row)
    assert row.status == JobStatus.succeeded and row.params["waiting_for"] is None


def test_a_refusal_is_a_sentence_and_no_second_try(
    db: Session, tools: FakeEngine, media: Path
) -> None:
    rec = original(db, media)
    text = "the audio is longer than the 1200 seconds this call takes"
    tools.on(
        "Separate", _refusing(grpc.StatusCode.INVALID_ARGUMENT, "DURATION_LIMIT", message=text)
    )
    row = separate(db, rec)
    assert row.status == JobStatus.failed
    assert row.error == (
        "this is too long to do at once: the engine takes at most 20 minutes; choose a shorter part"
    )
    no_model = _refusing(grpc.StatusCode.FAILED_PRECONDITION, message="no model finds spans")
    tools.on("Separate", no_model)
    assert "mark the places" in (separate(db, rec, find_spans="on").error or "")


@pytest.mark.parametrize(
    ("reason", "said"),
    [
        ("not_installed", "no sound separation: its model is not installed on the engine"),
        (
            "licence",
            "no sound separation: the licence of its model is not accepted on the engine",
        ),
    ],
)
def test_what_the_engine_lacks_is_not_asked_for(
    db: Session, tools: FakeEngine, media: Path, reason: str, said: str
) -> None:
    tools.features, tools.capabilities = [], [off("separation", reason, "sam")]
    row = separate(db, original(db, media))
    assert (row.status, row.error) == (JobStatus.failed, said)
    assert asked(tools, pb.SeparateRequest) == []


def test_progress_is_the_engines(
    db: Session, tools: FakeEngine, media: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[float] = []
    plain = JobContext.progress

    def progress(self: JobContext, fraction: float, *, force: bool = False) -> None:
        seen.append(fraction)
        plain(self, fraction, force=force)

    monkeypatch.setattr(JobContext, "progress", progress)

    def script(*_: Any) -> Iterator[Any]:
        for fraction in (0.0, 0.5, 0.25, 1.0):
            yield pb.SeparateResponse(fraction=fraction)
        yield from [*separated(TARGET, SOUND), *separated(RESIDUAL, REST)]

    tools.on("Separate", script)
    separate(db, original(db, media))
    assert seen == sorted(seen) and pytest.approx(0.475) in seen and seen[-1] == 0.95


def test_a_store_that_cannot_take_the_second_file_keeps_neither(
    db: Session, media: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rec = original(db, media)
    before = files(media)
    plain, puts = LocalStorage.put, []

    def put(self: LocalStorage, key: str, src: Path) -> int:
        puts.append(key)
        if len(puts) == 3:
            raise OSError(28, "No space left on device")
        return plain(self, key, src)

    monkeypatch.setattr(LocalStorage, "put", put)
    assert separate(db, rec).status == JobStatus.failed
    nothing_was_kept(db, rec, media, before)
