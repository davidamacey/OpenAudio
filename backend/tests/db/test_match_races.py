"""A run storing its matches while another transaction deletes one of the named recordings, or
stores the same pair: neither job fails (the unit half is tests/test_match_rows.py)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.db.enums import MatchKind, ModelTask
from app.db.models import ModelVersion, Recording, RecordingMatch
from app.db.session import session_scope
from app.repositories import matches as matches_repo
from app.storage.local import LocalStorage
from app.workers.handlers import fingerprints as handler
from tests.db import factories

pytestmark = pytest.mark.db


@pytest.fixture
def model_key(engine: Engine) -> Iterator[str]:
    """A model of this test's own, removed after the committed recordings and their runs are
    (fixtures end in the reverse of the order they are named in)."""
    key = f"race-{uuid4().hex}"
    yield key
    with Session(engine) as cleanup:
        cleanup.execute(delete(ModelVersion).where(ModelVersion.model_key.startswith(key)))
        cleanup.commit()


def _library(db: Session, key: str) -> tuple[Recording, Recording, int, int]:
    a, b = factories.recording(db), factories.recording(db)
    run_a = factories.run(db, a, ModelTask.fingerprint, key)
    run_b = factories.run(db, b, ModelTask.fingerprint, key)
    db.commit()
    return a, b, run_a.id, run_b.id


def _pair(a: int, b: int) -> list[dict[str, Any]]:
    span = {"start_s": 0.0, "end_s": 59.0, "other_start_s": 0.0, "other_end_s": 59.0}
    return [
        {
            **span,
            "recording_id": x,
            "other_recording_id": y,
            "kind": MatchKind.duplicate,
            "score": 1,
        }
        for x, y in ((a, b), (b, a))
    ]


def _replace(db: Session, recording_id: int, run_id: int, rows: list[dict[str, Any]]) -> None:
    matches_repo.replace_for(db, recording_id, run_id, rows)
    db.commit()


def test_a_recording_deleted_after_the_query_does_not_fail_the_job(
    model_key: str,
    committed: Callable[[], Session],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    db = committed()
    a, b, run_id, _ = _library(db, model_key)
    a_id, a_public, b_id, b_public = a.id, str(a.public_id), b.id, str(b.public_id)
    hit = {"path": b_public, "query_start": 0.0, "query_stop": 59.0, "match_count": 100}
    hit |= {"reference_start": 0.0, "reference_stop": 59.0}
    olaf = SimpleNamespace(
        store=lambda *_: None, query=lambda _p: [{"query_offset": 0.0, "matches": [hit]}]
    )
    real = matches_repo.indexed_originals

    def then_deleted(session: Session, ids: list[str]) -> dict[str, tuple[int, float]]:
        known = real(session, ids)
        assert b_public in known and a_public not in ids
        other = committed()
        other.execute(delete(Recording).where(Recording.id == b_id))
        other.commit()
        return known

    monkeypatch.setattr(handler.matches_repo, "indexed_originals", then_deleted)
    monkeypatch.setattr(handler, "Olaf", SimpleNamespace(for_library=lambda _home: olaf))
    monkeypatch.setattr(handler, "model_run", lambda *_: nullcontext((None, run_id)))
    rec = SimpleNamespace(id=a_id, public_id=a.public_id, parent_id=None, duration_s=60.0)
    ctx: Any = SimpleNamespace(
        require_recording=lambda: rec,
        canonical_path=lambda: tmp_path / "a.flac",
        settings=SimpleNamespace(fingerprint_dir=tmp_path / "index"),
        scratch=tmp_path,
        store=LocalStorage(tmp_path / "media"),
        session=session_scope,
        progress=lambda *_, **__: None,
    )
    handler.run_fingerprint(ctx)
    check = committed()
    assert check.scalars(select(RecordingMatch)).all() == []
    done = check.get(Recording, a_id)
    assert done is not None and done.fingerprinted_at is not None


def test_a_delete_in_progress_is_waited_for_and_its_rows_dropped(
    model_key: str, committed: Callable[[], Session]
) -> None:
    db = committed()
    a, b, run_id, _ = _library(db, model_key)
    a_id, b_id = a.id, b.id
    deleting = committed()
    deleting.execute(delete(Recording).where(Recording.id == b_id))
    with ThreadPoolExecutor(1) as pool:
        try:
            job = pool.submit(_replace, committed(), a_id, run_id, _pair(a_id, b_id))
            with pytest.raises(TimeoutError):
                job.result(timeout=1)
        finally:
            deleting.commit()
        job.result(timeout=30)
    assert committed().scalars(select(RecordingMatch)).all() == []


def test_two_runs_storing_one_pair_take_turns(
    model_key: str, committed: Callable[[], Session]
) -> None:
    db = committed()
    a, b, run_a, run_b = _library(db, model_key)
    a_id, b_id = a.id, b.id
    first = committed()
    matches_repo.replace_for(first, a_id, run_a, _pair(a_id, b_id))
    with ThreadPoolExecutor(1) as pool:
        try:
            second = pool.submit(_replace, committed(), b_id, run_b, _pair(a_id, b_id))
            with pytest.raises(TimeoutError):
                second.result(timeout=1)
        finally:
            first.commit()
        second.result(timeout=30)
    rows = committed().scalars(select(RecordingMatch)).all()
    assert sorted((r.recording_id, r.other_recording_id, r.run_id) for r in rows) == sorted(
        [(a_id, b_id, run_b), (b_id, a_id, run_b)]
    )
