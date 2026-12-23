"""A model the GPU worker can never load is not offered: the worker publishes its budget with the GPU
memory, and the ask engines, /v1 operations and status feed hold each model against it."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from celery.signals import worker_ready
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.ml import catalog
from app.workers import tasks
from tests.job_fakes import FakeRedis

RECORDING = "8d6c6a0e-6f0e-4c8b-9f0e-000000000001"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    for key in (catalog.VOXTRAL_KEY, "facebook/sam-audio-small", "facebook/sam-audio-base"):
        (tmp_path / "hub" / f"models--{key.replace('/', '--')}" / "snapshots" / "a1").mkdir(
            parents=True
        )
    return Settings.model_validate(
        {"postgres_password": "p1", "redis_password": "r1", "model_store_dir": str(tmp_path)}
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as c:
        yield c


def report(redis: FakeRedis, budget_gb: float) -> None:
    redis.values[catalog.GPU_KEY] = json.dumps(
        {"limit_mb": 12288, "used_mb": 0, "budget_mb": int(budget_gb * 1024)}
    )


def listen(client: TestClient) -> dict[str, object]:
    engines = client.get("/api/v1/ask/engines").json()
    return next(e for e in engines if e["engine"] == "listen")


def operations(client: TestClient) -> dict[str, dict[str, object]]:
    return {o["id"]: o for o in client.get("/v1/operations").json()["operations"]}


def test_listen_is_off_when_the_budget_is_too_small(
    client: TestClient, _redis_in_memory: FakeRedis
) -> None:
    report(_redis_in_memory, 10.0)
    engine = listen(client)
    assert engine["ready"] is False
    assert engine["model_key"] == catalog.VOXTRAL_KEY
    assert "needs 10.5 GB" in str(engine["reason"]) and "10.0 GB budget" in str(engine["reason"])
    assert "GPU_MEMORY_LIMIT_GB" in str(engine["reason"])
    describe = operations(client)["describe"]
    assert describe["ready"] is False and "needs 10.5 GB" in str(describe["reason"])
    for body in (
        {"operation": "describe"},
        {"operation": "ask", "params": {"question": "Who?", "engine": "listen"}},
    ):
        resp = client.post("/v1/jobs", json={**body, "recording_id": RECORDING})
        assert resp.status_code == 409 and resp.json()["code"] == "not_ready"
        assert "needs 10.5 GB" in resp.json()["detail"]


@pytest.mark.parametrize("budget_gb", [10.5, 22.0, None])
def test_listen_is_ready_when_it_fits_or_no_budget_is_known(
    client: TestClient, _redis_in_memory: FakeRedis, budget_gb: float | None
) -> None:
    if budget_gb is not None:
        report(_redis_in_memory, budget_gb)
    assert listen(client)["ready"] is True
    assert operations(client)["describe"]["ready"] is True


def test_the_status_feed_marks_a_model_that_cannot_fit(
    client: TestClient, _redis_in_memory: FakeRedis
) -> None:
    report(_redis_in_memory, 4.0)
    models = {m["id"]: m for m in client.get("/v1/status").json()["models"]}
    voxtral = models[catalog.VOXTRAL_KEY]
    assert voxtral["available"] is False and "4.0 GB budget" in voxtral["reason"]
    assert models["facebook/sam-audio-base"]["available"] is False
    small = models["facebook/sam-audio-small"]
    assert small["available"] is True and small["reason"] is None


def test_a_separation_size_that_cannot_fit_is_refused(
    client: TestClient, _redis_in_memory: FakeRedis
) -> None:
    report(_redis_in_memory, 4.0)
    assert operations(client)["separate"]["ready"] is True
    resp = client.post(
        "/v1/jobs",
        json={
            "operation": "separate",
            "recording_id": RECORDING,
            "params": {"prompt": "a dog", "size": "base"},
        },
    )
    assert resp.status_code == 409 and "needs 5.0 GB" in resp.json()["detail"]
    report(_redis_in_memory, 3.0)
    separate = operations(client)["separate"]
    assert separate["ready"] is False and "3.0 GB budget" in str(separate["reason"])


def test_the_gpu_worker_reports_its_budget_when_it_starts(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog, "_gpu_memory", lambda: {"limit_mb": 12288, "used_mb": 300})
    monkeypatch.setattr(catalog, "registry", lambda: SimpleNamespace(budget_gb=10.0))
    worker_ready.send(sender=tasks.celery_app)  # importing tasks connected them
    assert catalog.read_gpu(settings) == {"limit_mb": 12288, "used_mb": 300, "budget_mb": 10240}


def test_a_worker_without_a_gpu_reports_nothing(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(catalog, "_gpu_memory", lambda: None)
    worker_ready.send(sender=tasks.celery_app)  # importing tasks connected them
    assert catalog.read_gpu(settings) == {}


def test_a_budget_just_below_the_need_does_not_read_as_equal() -> None:
    # A 12 GB card's 0.9 share is 10.47 GB; at one decimal both numbers read "10.5 GB".
    reason = catalog.vram_shortfall(catalog.BY_KEY[catalog.VOXTRAL_KEY], {"budget_mb": 10721})
    assert reason is not None
    assert "needs 10.5 GB" in reason and "10.46 GB budget" in reason
