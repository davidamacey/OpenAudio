"""Every Redis caller shares one cached client with timeouts (no client built per call, none left
without a bound): queue claims, model state, GPU memory and the readiness check."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from app.core import redis_client
from app.jobs import claims
from app.ml import catalog
from app.services import system
from tests.job_fakes import FakeRedis

# The autouse fixture in conftest replaces `get_redis` with a fake; this is the real one.
REAL_GET_REDIS = redis_client.get_redis


def test_one_client_per_url_with_timeouts() -> None:
    redis_client.forget()
    try:
        first = REAL_GET_REDIS("redis://:pw@nowhere:6379/0")
        assert REAL_GET_REDIS("redis://:pw@nowhere:6379/0") is first
        kwargs = first.connection_pool.connection_kwargs
        assert kwargs["socket_timeout"] == redis_client.TIMEOUT_S
        assert kwargs["socket_connect_timeout"] == redis_client.TIMEOUT_S
    finally:
        redis_client.forget()


@pytest.fixture
def shared(monkeypatch: pytest.MonkeyPatch) -> FakeRedis:
    fake = FakeRedis()
    monkeypatch.setattr(redis_client, "get_redis", lambda *_a: fake)
    return fake


def test_every_caller_uses_the_shared_client(shared: FakeRedis) -> None:
    claims.record("cpu", clock=lambda: 5.0)
    assert shared.values[claims._key("cpu")] == "5.0"

    catalog._publish_state("vad", "loaded", False)
    assert json.loads(shared.hashes[catalog.STATE_KEY]["vad"])["state"] == "loaded"
    assert catalog.read_states(MagicMock())["vad"]["state"] == "loaded"

    shared.values[catalog.GPU_KEY] = json.dumps({"limit_mb": 10, "used_mb": 1})
    assert catalog.read_gpu(MagicMock()) == {"limit_mb": 10, "used_mb": 1}

    assert system._check_redis(MagicMock()).status == "ok"
    shared.down = True
    assert system._check_redis(MagicMock()).status == "fail"
