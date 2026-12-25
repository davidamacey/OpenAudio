"""The understanding surface without a database: engines, /v1 operations and their readiness, request
bounds, and the query queue route (understanding plan A2, A10, A11)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.core.celery import EMBED_TEXT_TASK, celery_app
from app.core.config import Settings, get_settings
from app.ml import catalog
from app.workers import tasks

OLD_OPERATIONS = {
    "clean",
    "separate",
    "diarize",
    "transcribe",
    "tag",
    "emotion",
    "label",
    "trim",
    "split",
    "redact",
    "export",
}
RECORDING = "8d6c6a0e-6f0e-4c8b-9f0e-000000000001"


def make_client(monkeypatch: pytest.MonkeyPatch, **extra: object) -> TestClient:
    settings = Settings.model_validate(
        {
            "postgres_password": "p1",
            "redis_password": "r1",
            "model_store_dir": "/nonexistent",
            **extra,
        }
    )
    monkeypatch.setattr(catalog, "read_states", lambda _s: {})
    monkeypatch.setattr(catalog, "read_gpu", lambda _s: {})
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with make_client(monkeypatch) as c:
        yield c


def test_engines_say_why_they_are_off(client: TestClient) -> None:
    engines = {e["engine"]: e for e in client.get("/api/v1/ask/engines").json()}
    assert engines["read"]["ready"] is False and "TEXT_LLM_URL" in engines["read"]["reason"]
    assert engines["listen"]["ready"] is False and engines["listen"]["max_audio_s"] == 600


def test_the_read_engine_is_ready_once_its_url_is_set(monkeypatch: pytest.MonkeyPatch) -> None:
    with make_client(monkeypatch, text_llm_url="http://llm.test/v1") as c:
        engines = {e["engine"]: e for e in c.get("/api/v1/ask/engines").json()}
        assert engines["read"]["ready"] is True and engines["read"]["model_key"] == "text-llm"


def test_old_operations_stay_and_new_ones_are_listed(client: TestClient) -> None:
    ops = {o["id"]: o for o in client.get("/v1/operations").json()["operations"]}
    new = {"describe", "ask", "quality", "sound_quality", "languages", "voice", "find"}
    assert set(ops) == OLD_OPERATIONS | new
    assert ops["describe"]["ready"] is False
    assert "question" in ops["ask"]["params"]["properties"]


def test_the_removed_fake_voice_operation_is_unknown(client: TestClient) -> None:
    resp = client.post("/v1/jobs", json={"operation": "synthetic", "recording_id": RECORDING})
    assert resp.status_code == 404 and resp.json()["code"] == "unknown_operation"


def test_v1_ask_with_the_read_engine_off_is_409(client: TestClient) -> None:
    resp = client.post(
        "/v1/jobs",
        json={"operation": "ask", "recording_id": RECORDING, "params": {"question": "Who?"}},
    )
    assert resp.status_code == 409 and resp.json()["code"] == "not_ready"
    assert "TEXT_LLM_URL" in resp.json()["detail"]


def test_v1_ask_needs_a_question(client: TestClient) -> None:
    resp = client.post("/v1/jobs", json={"operation": "ask", "recording_id": RECORDING})
    assert resp.status_code == 400 and resp.json()["code"] == "bad_params"


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/v1/recordings/" + RECORDING + "/find-clip", {"start_s": 0, "end_s": 61}),
        ("/api/v1/recordings/" + RECORDING + "/ask", {"question": "", "engine": "read"}),
        ("/api/v1/search/similar", {"recording_id": RECORDING, "start_s": 5, "end_s": 1}),
    ],
)
def test_bad_requests_are_refused_before_any_work(
    client: TestClient, path: str, body: dict[str, object]
) -> None:
    resp = client.post(path, json=body)
    assert resp.status_code == 422 and resp.json()["code"] == "validation_error"


def test_search_bounds_its_query(client: TestClient) -> None:
    assert client.get("/api/v1/search", params={"q": ""}).status_code == 422
    assert client.get("/api/v1/search", params={"q": "dog", "limit": 51}).status_code == 422


def test_embed_text_has_a_result_and_its_own_queue() -> None:
    task = celery_app.tasks[EMBED_TEXT_TASK]
    assert tasks.embed_text.name == EMBED_TEXT_TASK
    assert task.ignore_result is False
    assert celery_app.conf.task_ignore_result is True
    assert celery_app.conf.task_routes[EMBED_TEXT_TASK] == {"queue": "query"}
