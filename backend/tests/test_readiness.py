"""Readiness on a machine without a GPU: a missing GPU worker is reported, not a failure."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.schemas.system import Check, Readiness, Worker
from app.services import system


def _readiness(monkeypatch: pytest.MonkeyPatch, *queues: str) -> Readiness:
    ok = Check(status="ok")
    for name in ("_check_db", "_check_redis", "_check_storage"):
        monkeypatch.setattr(system, name, lambda *_: ok)
    found = [Worker(name=f"{q}@a", queues=[q], active=0) for q in queues]
    monkeypatch.setattr(system, "workers", lambda: found)
    return system.readiness(MagicMock(), MagicMock())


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
