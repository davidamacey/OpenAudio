"""Shared test setup.

Pure tests need no service. Tests marked `db` use the database named by tests/db_guard.py (never the live
one); `gpu` and `e2e` tests need the integration wave's containers.
"""

from __future__ import annotations

import os

import pytest

from tests.db_guard import test_database_name

# Settings refuse placeholder passwords; give the pure tests throwaway values (no connection is made).
os.environ.setdefault("POSTGRES_PASSWORD", "unit-test-only")
os.environ.setdefault("REDIS_PASSWORD", "unit-test-only")
os.environ["POSTGRES_DB"] = test_database_name(os.environ)


@pytest.fixture(autouse=True)
def _redis_in_memory(monkeypatch: pytest.MonkeyPatch) -> object:
    """Workers record claims and model state in Redis (app.core.redis_client); tests keep them in
    memory."""
    from app.core import redis_client
    from tests.job_fakes import FakeRedis

    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda *_a: fake)
    return fake
