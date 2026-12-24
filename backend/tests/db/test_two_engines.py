"""Jobs on an install with two engines: each kind goes to its own, and one that is away stops only its work."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.db.enums import JobKind, JobStatus, ModelTask
from app.engine._gen import engine_pb2 as pb
from app.engine.client import EngineClient
from app.jobs import flow
from app.workers.engine_job import UNREACHABLE_FOR
from app.workers.handlers import sound_tools
from tests.db.test_sound_tools import asked, children, job, original
from tests.db.understand_job import heard, run_it, runs
from tests.db.understand_job import job as analysis
from tests.engine.analysis_samples import always, answer
from tests.engine.fake_engine import SECRET, FakeEngine, serving
from tests.engine.media_samples import RESIDUAL, TARGET, cleaned, flac, separated

pytestmark = pytest.mark.db
FILE = flac(0.1)


def _makes_files(engine: FakeEngine) -> None:
    engine.features += ["media.separate", "media.denoise"]
    engine.on("Separate", lambda *_: iter([*separated(TARGET, FILE), *separated(RESIDUAL, FILE)]))
    engine.on("Denoise", lambda *_: cleaned(FILE))


@pytest.fixture
def db(committed: Callable[[], Session]) -> Session:
    return committed()


@pytest.fixture
def sound(
    ai: FakeEngine, sent: list, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[FakeEngine]:
    """The second engine. The first could make files too, so a job that lands there is seen."""
    secret = tmp_path / "sound-secret"
    secret.write_text(SECRET)
    fake = FakeEngine()
    fake.features = []
    for engine in (ai, fake):
        _makes_files(engine)
    [main] = sound_tools.sound_clients()
    with serving(fake) as target:
        client = EngineClient(target, secret, name="sound engine", tick_s=0.01)
        monkeypatch.setattr(sound_tools, "sound_clients", lambda: [client, main])
        yield fake
        client.close()


def test_kind_goes_to_its_engine(
    db: Session, ai: FakeEngine, sound: FakeEngine, media: Path
) -> None:
    rec = original(db, media)
    ai.on("Submit", always(answer(heard())))
    for row in (
        job(db, rec, JobKind.separation, prompt="a dog"),
        job(db, rec, JobKind.enhance, score_quality=False),
        analysis(db, rec, ["events"]),
    ):
        run_it(db, row)
        assert row.status == JobStatus.succeeded, row.error
    of_sounds = (pb.SeparateRequest, pb.DenoiseRequest)
    assert [len(asked(sound, kind)) for kind in of_sounds] == [1, 1]
    assert [len(asked(ai, kind)) for kind in of_sounds] == [0, 0]
    assert len(asked(ai, pb.SubmitRequest)) == 1 and asked(sound, pb.SubmitRequest) == []


def test_a_sound_engine_that_is_away_stops_only_its_work(
    db: Session,
    ai: FakeEngine,
    sent: list,
    media: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Its job waits where the user sees it, is given up after the bound, and never goes to the first."""
    _makes_files(ai)
    [main] = sound_tools.sound_clients()
    gone = EngineClient("127.0.0.1:9", tmp_path / "secret", name="sound engine")
    monkeypatch.setattr(sound_tools, "sound_clients", lambda: [gone, main])
    rec = original(db, media)
    row = run_it(db, job(db, rec, JobKind.separation, prompt="a dog"))
    assert row.status == JobStatus.queued and row.deliveries == 0
    assert row.params["waiting_for"].startswith("sound engine: the engine cannot be reached")

    ai.on("Submit", always(answer(heard())))
    assert run_it(db, analysis(db, rec, ["events"])).status == JobStatus.succeeded

    now = flow.now()
    monkeypatch.setattr(flow, "now", lambda: now + UNREACHABLE_FOR)
    run_it(db, row)
    gone.close()
    assert row.status == JobStatus.failed
    assert (row.error or "").startswith("Gave up after 15 minutes: sound engine: ")
    assert asked(ai, pb.SeparateRequest) == [] and children(db, rec) == []
    assert runs(db, rec, ModelTask.separation) == []
