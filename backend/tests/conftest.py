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
def _queue_claims_in_memory(monkeypatch: pytest.MonkeyPatch) -> object:
    """A worker records each claim in Redis (app.jobs.claims); tests keep them in memory."""
    from app.jobs import claims
    from tests.job_fakes import FakeRedis

    fake = FakeRedis()
    monkeypatch.setattr(claims, "_client", lambda: fake)
    return fake
