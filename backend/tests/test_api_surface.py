"""HTTP surface without a database: error shape, /v1 bearer rule, operations and status feed."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.core.config import Settings, get_settings
from app.ml import catalog


def make_client(monkeypatch: pytest.MonkeyPatch, token: str = "") -> TestClient:
    settings = Settings.model_validate(
        {
            "postgres_password": "p1",
            "redis_password": "r1",
            "api_token": token,
            "model_store_dir": "/nonexistent",
            "gpu_device_id": 1,
        }
    )
    monkeypatch.setattr(
        catalog,
        "read_states",
        lambda _s: {"mispeech/ced-base": {"state": "loaded", "busy": True, "since": 5}},
    )
    monkeypatch.setattr(catalog, "read_gpu", lambda _s: {"limit_mb": 49140, "used_mb": 1200})
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with make_client(monkeypatch) as c:
        yield c


def test_liveness_needs_nothing(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_unknown_routes_use_the_error_shape(client: TestClient) -> None:
    body = client.get("/api/v1/nope").json()
    assert body == {"detail": "Not Found", "code": "http_404"}


def test_validation_errors_use_the_error_shape(client: TestClient) -> None:
    resp = client.get("/api/v1/recordings/not-a-uuid")
    assert resp.status_code == 422
    assert resp.json()["code"] == "validation_error"


def test_v1_open_without_a_token(client: TestClient) -> None:
    assert client.get("/v1/operations").status_code == 200


def test_v1_needs_the_bearer_token_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    with make_client(monkeypatch, token="s3cret-token") as c:
        assert c.get("/v1/operations").status_code == 401
        assert c.get("/v1/operations", headers={"Authorization": "Bearer wrong"}).status_code == 401
        ok = c.get("/v1/operations", headers={"Authorization": "Bearer s3cret-token"})
        assert ok.status_code == 200
        assert c.get("/api/v1/nope").status_code == 404  # the UI surface has no token


def test_operations_say_what_is_missing(client: TestClient) -> None:
    ops = {o["id"]: o for o in client.get("/v1/operations").json()["operations"]}
    assert set(ops) >= {
        "clean",
        "separate",
        "diarize",
        "transcribe",
        "tag",
        "emotion",
        "label",
        "export",
    }
    assert ops["diarize"]["ready"] is False
    assert "diarization" in ops["diarize"]["reason"]
    assert ops["redact"]["ready"] is True
    assert "properties" in ops["separate"]["params"]


def test_unknown_operation_is_404_and_bad_params_400(client: TestClient) -> None:
    resp = client.post(
        "/v1/jobs",
        json={"operation": "teleport", "recording_id": "8d6c6a0e-6f0e-4c8b-9f0e-000000000001"},
    )
    assert resp.status_code == 404 and resp.json()["code"] == "unknown_operation"
    resp = client.post("/v1/jobs", json={"operation": "clean"})
    assert resp.status_code == 400 and resp.json()["code"] == "bad_params"


def test_status_feed_matches_open_speakers_shape(client: TestClient) -> None:
    feed = client.get("/v1/status").json()
    assert set(feed) == {"updated_at", "pools", "models"}
    assert feed["pools"][0] == {"name": "gpu1", "gpu": 1, "limit_mb": 49140, "used_mb": 1200}
    ced = next(m for m in feed["models"] if m["id"] == "mispeech/ced-base")
    assert ced["kind"] == "audio-processing"
    assert ced["state"] == "ready" and ced["busy"] is True and ced["since"] == 5
    assert ced["available"] is False and ced["reason"]
    assert "sound-event-tagging" in ced["capabilities"] and ced["best_for"]


def test_an_oversized_upload_is_refused_before_it_is_read(client: TestClient) -> None:
    limit = 2048 * 1024 * 1024 + 2 * 1024 * 1024
    resp = client.post(
        "/api/v1/recordings",
        content=b"x",
        headers={"Content-Length": str(limit), "Content-Type": "multipart/form-data; boundary=x"},
    )
    assert resp.status_code == 413 and resp.json()["code"] == "too_large"
