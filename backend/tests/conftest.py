"""Shared test setup.

Pure tests need no service. Tests marked `db` use the database named by tests/db_guard.py (never the live
one); `gpu` and `e2e` tests need the integration wave's containers.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from app.core.config import Settings, get_settings
from app.db import session
from tests.db_guard import test_database_name

# Settings refuse placeholder passwords; give the pure tests throwaway values (no connection is made).
os.environ.setdefault("POSTGRES_PASSWORD", "unit-test-only")
os.environ.setdefault("REDIS_PASSWORD", "unit-test-only")
os.environ["POSTGRES_DB"] = test_database_name(os.environ)


# Run in containers, where the environment is the deployment under test.
_CONTAINER_MARKS = ("db", "gpu", "e2e")
_SET_ABOVE = ("POSTGRES_PASSWORD", "REDIS_PASSWORD", "POSTGRES_DB")


def _forget_settings() -> None:
    get_settings.cache_clear()
    for value in list(vars(session).values()):
        if hasattr(value, "cache_clear"):
            value.cache_clear()


@pytest.fixture(autouse=True)
def _settings_from_defaults(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """A pure test reads the defaults, not the developer's shell: every variable that is a
    setting is removed, except those set above."""
    if any(request.node.get_closest_marker(mark) for mark in _CONTAINER_MARKS):
        yield
        return
    for name in list(os.environ):
        if name.lower() in Settings.model_fields and name not in _SET_ABOVE:
            monkeypatch.delenv(name)
    _forget_settings()
    yield
    _forget_settings()


@pytest.fixture(autouse=True)
def _redis_in_memory(monkeypatch: pytest.MonkeyPatch) -> object:
    """Workers record claims and model state in Redis (app.core.redis_client); tests keep them in
    memory."""
    from app.core import redis_client
    from tests.job_fakes import FakeRedis

    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda *_a: fake)
    return fake
