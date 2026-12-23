"""Database timeouts (hardening item 8): requests, workers and migrations connect with their own
limits, and a lock or statement timeout on a request answers 503.

No database is needed: SQLAlchemy's `do_connect` event shows the arguments the driver would get and
stops the connection there.
https://docs.sqlalchemy.org/en/20/core/events.html#sqlalchemy.events.DialectEvents.do_connect
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from psycopg import errors as pg_errors
from sqlalchemy import Engine, event
from sqlalchemy.exc import OperationalError

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.db import migrate, session
from app.db.session import get_db


class _Stop(Exception):
    pass


@pytest.fixture(autouse=True)
def fresh_engines() -> Iterator[None]:
    def clear() -> None:
        for value in list(vars(session).values()):
            if hasattr(value, "cache_clear"):
                value.cache_clear()

    clear()
    yield
    clear()


def _connect_params(action: Callable[[], object]) -> dict[str, Any]:
    seen: list[dict[str, Any]] = []

    def capture(_dialect: object, _record: object, _args: list, params: dict[str, Any]) -> None:
        seen.append(dict(params))
        raise _Stop

    event.listen(Engine, "do_connect", capture)
    try:
        with pytest.raises(_Stop):
            action()
    finally:
        event.remove(Engine, "do_connect", capture)
    return seen[0]


def _request_connect() -> None:
    next(get_db()).connection()


def _worker_connect() -> None:
    with session.session_scope() as db:
        db.connection()


def test_a_request_connects_with_connect_statement_and_lock_timeouts() -> None:
    params = _connect_params(_request_connect)
    assert params.get("connect_timeout") == 5
    assert params.get("options") == "-c statement_timeout=30s -c lock_timeout=5s"


def test_a_worker_gets_longer_statement_and_lock_timeouts() -> None:
    params = _connect_params(_worker_connect)
    assert params.get("connect_timeout") == 5
    assert params.get("options") == "-c statement_timeout=600s -c lock_timeout=60s"


def test_migrations_have_no_statement_or_lock_timeout() -> None:
    params = _connect_params(migrate.upgrade_to_head)
    assert params.get("connect_timeout") == 5
    assert "options" not in params


def test_a_password_with_url_characters_reaches_alembic(monkeypatch: pytest.MonkeyPatch) -> None:
    # The URL holds it percent-encoded, which Alembic's ini parser reads as interpolation.
    settings = Settings.model_validate({"postgres_password": "p@ss:w/rd", "redis_password": "r1"})
    monkeypatch.setattr(migrate, "get_settings", lambda: settings, raising=False)
    monkeypatch.setattr(session, "get_settings", lambda: settings)
    urls: list[str | None] = []
    monkeypatch.setattr(
        migrate.command,
        "upgrade",
        lambda cfg, _rev: urls.append(cfg.get_main_option("sqlalchemy.url")),
    )

    class _Conn:
        def __enter__(self) -> _Conn:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def execute(self, *_: object) -> None:
            return None

        def commit(self) -> None:
            return None

    monkeypatch.setattr(Engine, "connect", lambda _self: _Conn())
    migrate.upgrade_to_head()
    assert urls == [settings.database_url]


def _client_whose_database_raises(orig: Exception) -> TestClient:
    settings = get_settings()
    app = create_app(settings)

    def broken() -> None:
        raise OperationalError("SELECT 1", {}, orig)

    app.dependency_overrides[get_db] = broken
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    "orig",
    [
        pg_errors.LockNotAvailable("canceling statement due to lock timeout"),
        pg_errors.QueryCanceled("canceling statement due to statement timeout"),
    ],
)
def test_a_database_timeout_on_a_request_is_503(orig: Exception) -> None:
    resp = _client_whose_database_raises(orig).get("/api/v1/recordings")
    assert resp.status_code == 503
    assert resp.json()["code"] == "busy" and resp.headers["retry-after"] == "2"


def test_another_database_error_is_not_reported_as_busy() -> None:
    resp = _client_whose_database_raises(pg_errors.AdminShutdown("terminating")).get(
        "/api/v1/recordings"
    )
    assert resp.status_code == 500
