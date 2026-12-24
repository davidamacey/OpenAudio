"""Readiness on a machine without a GPU: a missing GPU worker is reported, not a failure."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.schemas.system import Check, Readiness, Worker
from app.services import engine_models, engine_steps, system


def _readiness(
    monkeypatch: pytest.MonkeyPatch, *queues: str, engine_url: str = "", has_engine: bool = True
) -> Readiness:
    ok = Check(status="ok")
    for name in ("_check_db", "_check_redis", "_check_storage"):
        monkeypatch.setattr(system, name, lambda *_: ok)
    found = [Worker(name=f"{q}@a", queues=[q], active=0) for q in queues]
    monkeypatch.setattr(system, "workers", lambda: found)
    settings = SimpleNamespace(engine_url=engine_url, engine_sound_url="", has_engine=has_engine)
    monkeypatch.setattr(system, "_steps_in_use", frozenset)
    return system.readiness(cast(Any, settings), cast(Any, None))


def test_ready_without_a_gpu_worker_and_says_why(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _readiness(monkeypatch, "cpu", "query")
    assert result.status == "degraded"
    assert result.checks["workers"] == Check(
        status="degraded", detail="degraded: no worker for queue gpu"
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
    monkeypatch.setattr(engine_models, "problem", lambda _steps: None)
    result = _readiness(monkeypatch, "cpu", "gpu", "query", engine_url=ENGINE)
    assert result.status == "fail"
    assert result.checks["workers"].detail == "no worker for queue engine"
    assert (
        _readiness(monkeypatch, "cpu", "gpu", "query", "engine", engine_url=ENGINE).status == "ok"
    )


def test_an_engine_that_does_not_answer_is_said_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(engine_steps, "problem", lambda: "the engine does not accept the secret")
    result = _readiness(monkeypatch, "cpu", "gpu", "query", "engine", engine_url=ENGINE)
    assert result.status == "degraded", "analysis waits for it, the rest works"
    assert "engine not reachable: the engine does not accept the secret" in str(
        result.checks["engine"].detail
    )


def test_an_install_without_an_engine_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set up without one, this app's own models do the steps; left out by the launcher, nothing does."""
    none = _readiness(monkeypatch, "cpu", "gpu", "query")
    assert none.status == "ok"
    assert none.checks["engine"] == Check(status="ok", detail="not deployed: ENGINE_URL is empty")
    queues = ("cpu", "gpu", "query", "engine")
    left_out = _readiness(monkeypatch, *queues, engine_url=ENGINE, has_engine=False)
    assert left_out.status == "degraded"
    assert str(left_out.checks["engine"].detail).startswith("not deployed on this install")


def test_the_worst_check_is_the_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _readiness(monkeypatch, "cpu").status == "fail", "no query worker beats no gpu worker"
