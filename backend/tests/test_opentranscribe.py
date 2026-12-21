"""The OpenTranscribe provider against a fake server with OpenTranscribe's documented responses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest

from app.core.config import Settings
from app.ml.runners.opentranscribe import OpenTranscribeClient, OpenTranscribeError, to_segments
from app.ml.runtime import AudioInput

TOKEN = "otst_" + "0" * 32 + "_" + "x" * 43


def settings() -> Settings:
    return Settings.model_validate(
        {
            "postgres_password": "p1",
            "redis_password": "r1",
            "transcription_provider": "opentranscribe",
            "opentranscribe_url": "http://ot.test",
            "opentranscribe_api_token": TOKEN,
        }
    )


class FakeOpenTranscribe:
    def __init__(self, statuses: list[str], *, words: bool = True) -> None:
        self.statuses = statuses
        self.words = words
        self.calls: list[tuple[str, str]] = []
        self.throttled = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        path = request.url.path
        if request.method == "POST" and path == "/api/files":
            if not self.throttled:
                self.throttled = True
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(200, headers={"X-File-ID": "f-1"}, json={"uuid": "f-1", "id": 7})
        if request.method == "GET" and path == "/api/files/f-1":
            status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            return httpx.Response(200, json={"status": status, "user_message": "decoder crashed"})
        if path == "/api/files/f-1/segments":
            cursor = request.url.params.get("segment_cursor")
            seg: dict[str, Any] = {
                "start_time": 0.0 if cursor is None else 2.0,
                "end_time": 1.5 if cursor is None else 3.0,
                "text": "Hello world" if cursor is None else "Bye",
                "speaker_label": "SPEAKER_00",
                "words": (
                    [[0.0, 0.5, 0, 5, 0.9], [0.6, 1.5, 6, 11, None]]
                    if cursor is None
                    else [[2.0, 3.0, 0, 3, 0.8]]
                )
                if self.words
                else None,
            }
            return httpx.Response(
                200,
                json={
                    "transcript_segments": [seg],
                    "next_segment_cursor": "c2" if cursor is None else None,
                    "redaction_pending": False,
                },
            )
        if request.method == "DELETE":
            return httpx.Response(204 if path.endswith("f-1") else 202)
        return httpx.Response(404)


def client_for(fake: FakeOpenTranscribe) -> OpenTranscribeClient:
    http = httpx.Client(
        base_url="http://ot.test",
        transport=httpx.MockTransport(fake),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    return OpenTranscribeClient(settings(), client=http, sleep=lambda _s: None)


def _input(tmp_path: Path) -> AudioInput:
    path = tmp_path / "a.flac"
    path.write_bytes(b"fLaC")
    return AudioInput(np.zeros(16000, np.float32), path, None)


def test_transcribes_with_word_times_across_pages_and_cleans_up(tmp_path: Path) -> None:
    fake = FakeOpenTranscribe(["queued", "processing", "completed"])
    transcript = client_for(fake).transcribe(_input(tmp_path))
    assert [s.text for s in transcript.segments] == ["Hello world", "Bye"]
    assert [(w.word, w.start_s, w.end_s, w.confidence) for w in transcript.segments[0].words] == [
        ("Hello", 0.0, 0.5, 0.9),
        ("world", 0.6, 1.5, None),
    ]
    assert transcript.model_key == "opentranscribe"
    assert ("DELETE", "/api/files/f-1") in fake.calls
    assert ("DELETE", "/api/files/f-1/purge") in fake.calls


def test_a_failed_transcription_reports_the_service_message_and_still_deletes(
    tmp_path: Path,
) -> None:
    fake = FakeOpenTranscribe(["processing", "error"])
    with pytest.raises(OpenTranscribeError, match="decoder crashed"):
        client_for(fake).transcribe(_input(tmp_path))
    assert ("DELETE", "/api/files/f-1") in fake.calls


def test_segments_without_word_timings_keep_their_text() -> None:
    segs = to_segments([{"start_time": 1.0, "end_time": 2.0, "text": "x", "words": None}])
    assert segs[0].text == "x" and segs[0].words == []


def test_settings_refuse_the_provider_without_url_and_token() -> None:
    with pytest.raises(ValueError, match="OPENTRANSCRIBE_URL"):
        Settings.model_validate(
            {
                "postgres_password": "p1",
                "redis_password": "r1",
                "transcription_provider": "opentranscribe",
            }
        )
