"""Index writers hold the advisory lock while Olaf runs, with no database session or transaction
open meanwhile (hardening item 12). Mutual exclusion itself is a database test
(tests/db/test_bounds.py)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from app.cli import fingerprints as cli
from app.sound.olaf import OlafError
from app.workers.context import JobFailed
from app.workers.handlers import fingerprints as handler


class _World:
    """Records what is open when Olaf writes to the index."""

    def __init__(self) -> None:
        self.sessions = 0
        self.locked = False
        self.writes: list[tuple[int, bool]] = []  # (open sessions, lock held)
        self.failure: OlafError | None = None

    def execute(self, statement: object, *_: object) -> None:
        if "pg_advisory_unlock" in str(statement):
            self.locked = False
        elif "pg_advisory" in str(statement):
            self.locked = True

    @contextmanager
    def session(self) -> Iterator[_World]:
        self.sessions += 1
        try:
            yield self
        finally:
            self.sessions -= 1

    def connect(self) -> Any:  # the direct engine's connections
        return nullcontext(self)

    def store(self, *_: object) -> None:
        self.writes.append((self.sessions, self.locked))
        if self.failure is not None:
            raise self.failure

    def query(self, *_: object) -> list[dict[str, Any]]:
        return []


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> _World:
    world = _World()
    for module in (handler, cli):
        monkeypatch.setattr(module, "get_direct_engine", lambda: world, raising=False)
    return world


def _job(world: _World, tmp_path: Path) -> Any:
    rec = SimpleNamespace(id=1, public_id=uuid4(), parent_id=None, duration_s=2.0)
    return SimpleNamespace(
        require_recording=lambda: rec,
        canonical_path=lambda: tmp_path / "a.flac",
        settings=SimpleNamespace(fingerprint_dir=tmp_path / "index"),
        scratch=tmp_path / "scratch",
        session=world.session,
        progress=lambda *_, **__: None,
    )


@pytest.fixture
def olaf_job(world: _World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(handler, "Olaf", SimpleNamespace(for_library=lambda _home: world))
    monkeypatch.setattr(handler, "model_run", lambda *_: nullcontext((None, 7)))
    monkeypatch.setattr(handler, "finish_run", lambda *_: None)


def test_a_fingerprint_job_writes_under_the_lock_with_no_session_open(
    world: _World, olaf_job: None, tmp_path: Path
) -> None:
    handler.run_fingerprint(_job(world, tmp_path))
    assert world.writes == [(0, True)]
    assert not world.locked


def test_the_lock_is_released_when_olaf_fails(
    world: _World, olaf_job: None, tmp_path: Path
) -> None:
    world.failure = OlafError("olaf store failed")
    with pytest.raises(JobFailed, match="olaf store failed"):
        handler.run_fingerprint(_job(world, tmp_path))
    assert world.writes == [(0, True)] and not world.locked


def test_a_rebuild_indexes_under_the_lock_with_no_session_open(
    world: _World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rec = SimpleNamespace(id=1, public_id=uuid4(), canonical_key="a.flac")
    settings = SimpleNamespace(fingerprint_dir=tmp_path / "index", scratch_dir=tmp_path)
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(cli, "get_storage", lambda: SimpleNamespace(local_path=lambda k: k))
    monkeypatch.setattr(cli, "live_folder", lambda: tmp_path / "live")
    monkeypatch.setattr(cli, "session_scope", world.session)
    monkeypatch.setattr(
        cli.rec_repo, "ready_page", lambda _db, *, after_id, **_: [] if after_id else [rec]
    )

    def for_library(_home: Path, folder: Path) -> _World:
        folder.mkdir()
        return world

    monkeypatch.setattr(cli.olaf.Olaf, "for_library", for_library)
    assert cli.rebuild() == 0
    assert world.writes == [(0, True)] and not world.locked
