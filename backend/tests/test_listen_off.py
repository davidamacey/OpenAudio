"""Where the model that hears audio runs nowhere (no GPU, or LISTEN_LAYOUT says off), a question or a caption
gets the reason and never a job that waits for ever, or one that loads the model beside the audio engine."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast, get_args

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import ListenLayout, Settings, get_settings
from app.core.errors import Conflict
from app.db.enums import AskEngine, JobKind, JobStatus, RecordingStatus, RequestedVia
from app.jobs import flow
from app.ml import catalog
from app.schemas.recordings import AnalyzeOptions
from app.schemas.system import AnalysisSettings
from app.schemas.understanding import AskRequest
from app.services import analysis_defaults, ask, jobs, tool, work
from app.workers.context import JobContext, JobFailed
from app.workers.handlers import asking, ingest
from tests.job_fakes import FakeDb, FakeJobs, scope

OFF: dict[str, tuple[str, str]] = {
    "no GPU": ("", "without a GPU"),
    "off": ("off", "switched off"),
    "off_no_room": ("off_no_room", "no room"),
    "off_need_unknown": ("off_need_unknown", "run ./setup-openaudio.sh again"),
    "off_sound_card": ("off_sound_card", "sound separation"),
    "off_shared_engine": ("off_shared_engine", "OpenTranscribe's audio engine does not use"),
}


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """The app's settings, with Voxtral in the store and nothing in its way."""
    found = get_settings()
    name = f"models--{catalog.VOXTRAL_KEY.replace('/', '--')}"
    (tmp_path / "hub" / name / "snapshots" / "a1").mkdir(parents=True)
    monkeypatch.setattr(found, "model_store_dir", tmp_path)
    assert ask.listen_off_reason(found) is None
    return found


@pytest.fixture(params=OFF)
def off(
    request: pytest.FixtureRequest, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> tuple[Settings, str]:
    layout, words = OFF[request.param]
    monkeypatch.setattr(settings, "listen_layout", layout)
    if not layout:
        monkeypatch.setattr(settings, "gpu_choice", "none")
    return settings, words


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeJobs:
    monkeypatch.setattr(analysis_defaults, "load", lambda _db: AnalysisSettings())
    return FakeJobs().install(monkeypatch)


def _db(fake: FakeJobs) -> Session:
    return cast(Session, FakeDb(fake))


def test_every_layout_that_is_off_has_a_reason() -> None:
    assert {x for x in get_args(ListenLayout) if x.startswith("off")} == set(ask.LAYOUT_OFF)


def test_ask_audio_when_off(
    off: tuple[Settings, str], fake: FakeJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, words = off
    rec = SimpleNamespace(id=1, status=RecordingStatus.ready, canonical_key="k", duration_s=10.0)
    monkeypatch.setattr(ask, "get_row", lambda *_a: rec)
    monkeypatch.setattr(ask.repo, "create", lambda *_a, **_k: SimpleNamespace(public_id=None))
    body = AskRequest(question="What is that sound?", engine=AskEngine.listen)
    with pytest.raises(Conflict, match=words) as refused:
        ask.ask(_db(fake), settings, cast(Any, None), body, via=RequestedVia.ui)
    assert refused.value.code == "not_ready" and fake.rows == {}
    listen = next(e for e in ask.engines(settings) if e.engine == AskEngine.listen)
    assert not listen.ready and words in (listen.reason or "")


def test_the_reason_says_what_works_instead(
    off: tuple[Settings, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, _ = off
    assert "once TEXT_LLM_URL names a text model" in (ask.listen_off_reason(settings) or "")
    monkeypatch.setattr(settings, "text_llm_url", "http://llm.test/v1")
    reason = ask.listen_off_reason(settings) or ""
    assert reason.endswith("Text questions (the read engine) work")
    read = next(e for e in ask.engines(settings) if e.engine == AskEngine.read)
    assert read.ready


def test_the_tool_api_and_the_status_feed_give_the_same_reason(off: tuple[Settings, str]) -> None:
    settings, _ = off
    reason = ask.listen_off_reason(settings)
    check = tool.OPERATIONS["describe"].check
    assert check is not None and check(settings, cast(Any, None)) == reason
    [voxtral] = [m for m in tool.status_feed(settings).models if m.id == catalog.VOXTRAL_KEY]
    assert (voxtral.available, voxtral.reason) == (False, reason)


def _chain(fake: FakeJobs, steps: list[Any]) -> Any:
    return work.build_analyze_chain(_db(fake), 1, steps, AnalyzeOptions(), via=RequestedVia.ui)


def test_captions_among_other_steps_are_skipped_with_the_reason(
    off: tuple[Settings, str], fake: FakeJobs
) -> None:
    settings, _ = off
    chain = _chain(fake, ["vad", "caption"])
    db = _db(fake)
    flow.start_children(db, chain)
    vad, caption = fake.kids(chain)
    reason = ask.listen_off_reason(settings)
    assert (caption.status, caption.error) == (JobStatus.skipped, reason)
    assert caption.finished_at is not None and caption.celery_id is None
    flow.finish(db, vad, JobStatus.succeeded, summary="Found speech.")
    assert (chain.status, chain.summary) == (JobStatus.succeeded, f"Found speech. {reason}")


def test_captions_alone_are_refused(off: tuple[Settings, str], fake: FakeJobs) -> None:
    with pytest.raises(Conflict, match=off[1]):
        _chain(fake, ["caption"])
    assert fake.rows == {}


def test_captions_run_where_the_model_does(settings: Settings, fake: FakeJobs) -> None:
    [caption] = fake.kids(_chain(fake, ["caption"]))
    assert (caption.status, caption.error, caption.finished_at) == (JobStatus.queued, None, None)


def test_an_upload_leaves_captions_out(
    off: tuple[Settings, str], fake: FakeJobs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refusing the saved step would fail the import, and with it the recording."""
    saved = AnalysisSettings(steps=["caption"])
    monkeypatch.setattr(analysis_defaults, "load", lambda _db: saved)
    ctx = SimpleNamespace(session=lambda: scope(FakeDb(fake)), settings=off[0])
    ingest._queue_analysis(cast(JobContext, ctx), 1)
    assert fake.rows == {}


@pytest.mark.parametrize("kind", [JobKind.ask_audio, JobKind.caption])
def test_a_retry_is_refused(off: tuple[Settings, str], fake: FakeJobs, kind: JobKind) -> None:
    old = fake.new(kind, status=JobStatus.failed)
    with pytest.raises(Conflict, match=off[1]):
        jobs.retry_job(_db(fake), old.public_id)
    assert list(fake.rows.values()) == [old]


@pytest.mark.parametrize(
    ("kind", "run"), [(JobKind.ask_audio, asking.run_ask), (JobKind.caption, asking.run_caption)]
)
def test_a_job_from_before_does_not_load_the_model(
    off: tuple[Settings, str], monkeypatch: pytest.MonkeyPatch, kind: JobKind, run: Any
) -> None:
    def never(*_a: object, **_k: object) -> None:
        raise AssertionError("the model would be loaded beside the audio engine")

    monkeypatch.setattr(asking.catalog, "registry", never)
    monkeypatch.setattr(asking, "model_run", never)
    ctx = SimpleNamespace(
        kind=kind,
        params={"question": "What is that sound?"},
        settings=off[0],
        require_recording=lambda: SimpleNamespace(id=1, duration_s=10.0),
    )
    with pytest.raises(JobFailed, match=off[1]):
        run(ctx)


# --- settings --------------------------------------------------------------------------------------


def test_an_unknown_layout_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LISTEN_LAYOUT", "of")
    with pytest.raises(ValidationError, match="listen_layout"):
        Settings()


@pytest.mark.parametrize(
    ("both", "own", "shown"),
    [("1", "", 1), ("1", "2", 2), ("1", "GPU-3f2a", None), ("GPU-3f2a", "", None)],
)
def test_the_feed_shows_the_workers_card(
    monkeypatch: pytest.MonkeyPatch, both: str, own: str, shown: int | None
) -> None:
    monkeypatch.setenv("GPU_DEVICE_ID", both)
    monkeypatch.setenv("LISTEN_GPU_DEVICE_ID", own)
    feed = tool.status_feed(Settings())
    assert {m.gpu for m in feed.models if m.id == catalog.VOXTRAL_KEY} == {shown}


@pytest.mark.parametrize(
    ("layout", "limit", "fits"),
    [("own", None, True), ("", None, False), ("shared", 11.0, True), ("own", 8.0, False)],
)
def test_the_listen_model_fits_a_12_gb_card_of_its_own(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    layout: str,
    limit: float | None,
    fits: bool,
) -> None:
    """Of such a card CUDA gives 11.63 GB, nine tenths of which are too few."""
    total = int(11.63 * 1024**3)
    cuda = SimpleNamespace(
        is_available=lambda: True,
        mem_get_info=lambda: (total, total),
        set_per_process_memory_fraction=lambda _share: None,
    )
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda))
    monkeypatch.setattr(settings, "listen_layout", layout)
    monkeypatch.setattr(settings, "gpu_memory_limit_gb", limit)
    budget = catalog._budget_gb(settings)
    assert (budget >= catalog.BY_KEY[catalog.VOXTRAL_KEY].vram_gb) is fits and budget < 11.63
