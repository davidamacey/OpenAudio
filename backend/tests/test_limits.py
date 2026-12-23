"""The bounds the frontend reads are the ones the request schemas enforce."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.app import create_app
from app.core.config import Settings
from app.schemas import common, understanding


def test_limits_are_served_from_the_schema_constants() -> None:
    settings = Settings.model_validate(
        {"postgres_password": "p1", "redis_password": "r1", "model_store_dir": "/nonexistent"}
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/limits").json() == {
            "max_excerpt_s": understanding.MAX_EXCERPT_S,
            "max_measure_s": understanding.MAX_MEASURE_S,
            "max_clip_s": understanding.MAX_CLIP_S,
            "max_search_limit": understanding.MAX_SEARCH_LIMIT,
            "max_question_chars": understanding.MAX_QUESTION_CHARS,
            "max_bulk_delete": common.MAX_BULK_DELETE,
        }
