"""Readiness on a machine without a GPU: a missing GPU worker is reported, not a failure."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.schemas.system import Check, Readiness, Worker
from app.services import engine_models, engine_steps, system


def _readiness(monkeypatch: pytest.MonkeyPatch, *queues: str, engine_url: str = "") -> Readiness:
    ok = Check(status="ok")
    for name in ("_check_db", "_check_redis", "_check_storage"):
        monkeypatch.setattr(system, name, lambda *_: ok)
    found = [Worker(name=f"{q}@a", queues=[q], active=0) for q in queues]
    monkeypatch.setattr(system, "workers", lambda: found)
    settings = SimpleNamespace(engine_url=engine_url)
    return system.readiness(cast(Any, settings), cast(Any, None))


def test_ready_without_a_gpu_worker_and_says_why(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _readiness(monkeypatch, "cpu", "query")
    assert result.status == "ok"
    assert result.checks["workers"] == Check(
        status="ok", detail="degraded: no worker for queue gpu"
    )


@pytest.mark.parametrize("missing", ["cpu", "query"])
def test_not_ready_without_a_required_worker(monkeypatch: pytest.MonkeyPatch, missing: str) -> None:
    result = _readiness(monkeypatch, *({"cpu", "gpu", "query"} - {missing}))
    assert result.status == "fail"
    assert result.checks["workers"].detail == f"no worker for queue {missing}"


ENGINE = "http://ot-engine:8711"


def test_an_engine_without_a_worker_for_its_jobs_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    """Its analysis would stay queued for ever, and the steps after it."""
    monkeypatch.setattr(engine_steps, "problem", lambda: None)
    monkeypatch.setattr(engine_models, "problem", lambda: None)
    result = _readiness(monkeypatch, "cpu", "gpu", "query", engine_url=ENGINE)
    assert result.status == "fail"
    assert result.checks["workers"].detail == "no worker for queue engine"
    assert (
        _readiness(monkeypatch, "cpu", "gpu", "query", "engine", engine_url=ENGINE).status == "ok"
    )
    assert _readiness(monkeypatch, "cpu", "gpu", "query").checks.keys() == {
        "database",
        "redis",
        "workers",
        "storage",
    }


def test_an_engine_that_does_not_answer_is_said_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(engine_steps, "problem", lambda: "the engine does not accept the secret")
    result = _readiness(monkeypatch, "cpu", "gpu", "query", "engine", engine_url=ENGINE)
    assert result.status == "ok", "jobs wait for it, the rest works"
    assert "engine not reachable: the engine does not accept the secret" in str(
        result.checks["engine"].detail
    )
