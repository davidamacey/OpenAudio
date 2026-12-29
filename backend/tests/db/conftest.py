"""Database fixtures: the `_test` database is created when missing, upgraded to head, and every test
runs inside a transaction that is rolled back (`db`). Tests of locking and concurrency need real
commits on separate connections (`committed`); `queries` counts the statements a call sends."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, delete, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Collection, Identity, Job, Recording
from app.engine.client import EngineClient
from app.jobs import claims, flow
from app.services import engine_steps
from app.storage.local import LocalStorage
from app.workers import context, engine_job
from app.workers.handlers import sound_tools, understand
from tests.engine.fake_engine import SECRET, FakeEngine, serving

type Counted = Callable[[Session], AbstractContextManager[list[str]]]
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def alembic_config(url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("script_location", str(ALEMBIC_INI.parent / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


@pytest.fixture(scope="session")
def database_url() -> str:
    url = get_settings().database_url
    name = make_url(url).database or ""
    assert name.endswith("_test"), f"refusing to use {name!r} as a test database"
    admin = create_engine(make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()
    return url


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config(database_url), "head")
    eng = create_engine(database_url)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose commits become savepoints of one outer transaction, rolled back after."""
    with engine.connect() as conn:
        outer = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint", autoflush=False)
        try:
            yield session
        finally:
            session.close()
            outer.rollback()


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[str, str, int]]]:
    """Record the tasks the after-commit hook would send to Celery."""
    calls: list[tuple[str, str, int]] = []
    previous = flow.set_sender(
        lambda name, queue, job_id, _tid, _delay: calls.append((name, queue, job_id))
    )
    yield calls
    flow.set_sender(previous)


@pytest.fixture
def committed(engine: Engine) -> Iterator[Callable[[], Session]]:
    """Sessions that really commit, each on its own connection, so two transactions can wait on
    each other's row locks (and the workers' `session_scope` sees their rows). Jobs, recordings,
    people and collections created during the test are deleted after it (dependent rows by cascade)."""
    with engine.connect() as conn:
        started = conn.execute(text("SELECT clock_timestamp()")).scalar_one()
    sessions: list[Session] = []

    def make() -> Session:
        session = Session(engine)
        sessions.append(session)
        return session

    try:
        yield make
    finally:
        for session in sessions:
            session.close()
        with Session(engine) as cleanup:
            cleanup.execute(delete(Job).where(Job.created_at >= started))
            cleanup.execute(delete(Recording).where(Recording.created_at >= started))
            cleanup.execute(delete(Identity).where(Identity.created_at >= started))
            cleanup.execute(delete(Collection).where(Collection.created_at >= started))
            cleanup.commit()


@pytest.fixture
def queries(db: Session, counted: Counted) -> Callable[[], AbstractContextManager[list[str]]]:
    """`with queries() as seen:` collects every statement the `db` session sends meanwhile (an
    executemany counts once), for tests that a request's query count does not grow with its input."""
    return lambda: counted(db)


@pytest.fixture
def counted() -> Counted:
    """As `queries`, of the session it is given."""

    @contextmanager
    def counting(db: Session) -> Iterator[list[str]]:
        seen: list[str] = []
        conn = db.connection()

        def grab(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
            seen.append(statement)

        event.listen(conn, "before_cursor_execute", grab)
        try:
            yield seen
        finally:
            event.remove(conn, "before_cursor_execute", grab)

    return counting


@pytest.fixture
def media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder a worker stores files in."""
    folder = tmp_path / "media"
    monkeypatch.setattr(get_settings(), "media_dir", folder)
    monkeypatch.setattr(get_settings(), "scratch_dir", tmp_path / "scratch")
    monkeypatch.setattr(context, "get_storage", lambda: LocalStorage(folder))
    monkeypatch.setattr(claims, "record", lambda _queue: None)
    return folder


@pytest.fixture(autouse=True)
def _no_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """The running stack may have an engine, and a test that wants one asks for `ai`."""
    monkeypatch.setattr(get_settings(), "engine_url", Settings.model_fields["engine_url"].default)


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, media: Path) -> Iterator[FakeEngine]:
    """The fake engine, for the job that asks it and for the task that stops jobs there."""
    secret = tmp_path / "secret"
    secret.write_text(SECRET)
    fake = FakeEngine()
    fake.features = [f"jobs.analysis.{slot}" for slot in ("events", "affect", "noise")]
    fake.features.append("jobs.collect")
    with serving(fake) as target:
        client = EngineClient(target, secret, tick_s=0.01)
        for module in (understand, engine_job):
            monkeypatch.setattr(module, "get_client", lambda: client)
        monkeypatch.setattr(sound_tools, "sound_clients", lambda: [client])
        monkeypatch.setattr(get_settings(), "engine_url", f"http://{target}")
        # The task that stops jobs in the engine, without the broker.
        monkeypatch.setattr(flow, "_celery_cancel_in_engine", engine_job.cancel_jobs)
        yield fake
        client.close()


@pytest.fixture
def sound_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    """An engine for sounds is set up and offers everything; nothing asks it."""
    monkeypatch.setattr(get_settings(), "engine_sound_url", "http://ot-engine:8711")
    monkeypatch.setattr(engine_steps, "why_sound_off", dict)
