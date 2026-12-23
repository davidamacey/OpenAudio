"""Timeouts and locks against the real server (hardening items 8 and 12): a locked row turns a
request into a 503 within the lock timeout, and the fingerprint index lock has one holder, which
holds no transaction."""

from __future__ import annotations

import threading
import time
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, delete, select, text
from sqlalchemy.orm import Session

from app.api.app import create_app
from app.core.config import get_settings
from app.db import session
from app.db.models import Recording
from app.repositories import matches
from tests.db import factories

pytestmark = pytest.mark.db


@pytest.fixture
def short_lock_timeout(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def clear() -> None:
        get_settings.cache_clear()
        session.get_engine.cache_clear()
        session._session_factory.cache_clear()

    monkeypatch.setenv("DB_LOCK_TIMEOUT_S", "1")
    clear()
    yield
    session.get_engine().dispose()
    monkeypatch.delenv("DB_LOCK_TIMEOUT_S")
    clear()


@pytest.fixture
def committed_recording(engine: Engine) -> Iterator[Recording]:
    """A row other connections can see; removed afterwards."""
    with Session(engine, expire_on_commit=False) as setup:
        rec = factories.recording(setup, source_sha256=uuid.uuid4().hex * 2)
        setup.commit()
    try:
        yield rec
    finally:
        with Session(engine) as cleanup:
            cleanup.execute(delete(Recording).where(Recording.id == rec.id))
            cleanup.commit()


def test_a_request_waiting_for_a_locked_row_answers_503(
    engine: Engine, committed_recording: Recording, short_lock_timeout: None
) -> None:
    client = TestClient(create_app(get_settings()), raise_server_exceptions=False)
    with Session(engine) as holder:
        holder.execute(
            select(Recording.id).where(Recording.id == committed_recording.id).with_for_update()
        )
        started = time.monotonic()
        resp = client.patch(
            f"/api/v1/recordings/{committed_recording.public_id}", json={"name": "renamed"}
        )
        waited = time.monotonic() - started
        holder.rollback()
    assert resp.status_code == 503 and resp.json()["code"] == "busy"
    assert resp.headers["retry-after"] == "2"
    assert 0.9 < waited < 4.0


def _lock_holders(engine: Engine) -> list[tuple[str, object]]:
    """(state, xact_start) of the sessions holding the fingerprint index lock."""
    with engine.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT a.state, a.xact_start FROM pg_locks l JOIN pg_stat_activity a USING (pid) "
                "WHERE l.locktype = 'advisory' AND l.objid = :k AND l.granted "
                "AND a.datname = current_database()"
            ),
            {"k": matches.FINGERPRINT_LOCK},
        )
        return [(state, started) for state, started in rows]


def test_the_index_lock_has_one_holder_and_no_open_transaction(engine: Engine) -> None:
    second_in = threading.Event()

    def take() -> None:
        with matches.lock_index(session.get_direct_engine()):
            second_in.set()

    waiter = threading.Thread(target=take, daemon=True)
    with matches.lock_index(session.get_direct_engine()):
        waiter.start()
        assert not second_in.wait(1.0)  # the second holder waits
        assert _lock_holders(engine) == [("idle", None)]
    assert second_in.wait(10.0)
    waiter.join(10.0)
    assert _lock_holders(engine) == []
