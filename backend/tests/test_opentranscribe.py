"""The OpenTranscribe provider against a fake server with OpenTranscribe's documented responses."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import httpx
import numpy as np
import pytest

from app.core.config import Settings
from app.db.enums import JobKind, JobStatus
from app.ml.runners.opentranscribe import (
    POLL_S,
    OpenTranscribeClient,
    OpenTranscribeError,
    to_segments,
)
from app.ml.runtime import AudioInput
from app.storage.local import LocalStorage
from app.workers import context
from app.workers.context import JobCancelled
from app.workers.handlers import language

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


def client_for(
    fake: Callable[[httpx.Request], httpx.Response],
    sleep: Callable[[float], None] = lambda _s: None,
) -> OpenTranscribeClient:
    http = httpx.Client(
        base_url="http://ot.test",
        transport=httpx.MockTransport(fake),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    return OpenTranscribeClient(settings(), client=http, sleep=sleep)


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


class _Cancel:
    """A job cancelled while the client first sleeps; `check` then raises, as ctx.progress does."""

    def __init__(self) -> None:
        self.asked = False
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.asked = True

    def check(self) -> None:
        if self.asked:
            raise JobCancelled("cancelled")


def test_a_cancel_during_the_wait_stops_within_one_poll_and_deletes_the_remote_file(
    tmp_path: Path,
) -> None:
    fake, cancel = FakeOpenTranscribe(["processing"]), _Cancel()
    fake.throttled = True
    client = client_for(fake, sleep=cancel.sleep)
    with pytest.raises(JobCancelled):
        client.transcribe(replace(_input(tmp_path), check=cancel.check))
    assert cancel.sleeps == [POLL_S]
    # OpenTranscribe cancels a file's running task when the file is deleted.
    assert fake.calls[-2:] == [("DELETE", "/api/files/f-1"), ("DELETE", "/api/files/f-1/purge")]


def test_a_cancel_during_a_long_rate_limit_is_seen_within_one_poll(tmp_path: Path) -> None:
    cancel = _Cancel()
    client = client_for(
        lambda _r: httpx.Response(429, headers={"Retry-After": "600"}), sleep=cancel.sleep
    )
    with pytest.raises(JobCancelled):
        client.transcribe(replace(_input(tmp_path), check=cancel.check))
    assert cancel.sleeps == [POLL_S]


def test_cancelling_the_job_stops_its_transcription(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The transcription step hands the runner the job's own cancel check (JobContext.progress)."""
    fake = FakeOpenTranscribe(["processing"])
    fake.throttled = True
    job = SimpleNamespace(status=JobStatus.running, progress=0.0)

    def cancelled_while_asleep(_seconds: float) -> None:
        assert job.status == JobStatus.running, "the client slept again after the cancel"
        job.status = JobStatus.cancelling

    runner = client_for(fake, sleep=cancelled_while_asleep)
    ctx = context.JobContext(
        job_id=1,
        public_id=uuid4(),
        kind=JobKind.transcription,
        params={"options": {}},
        recording=None,
        collection_id=None,
        scratch=tmp_path,
        settings=settings(),
        store=cast(LocalStorage, None),
    )
    monkeypatch.setattr(context.JobContext, "session", lambda _self: nullcontext(None))
    monkeypatch.setattr(context.JobContext, "require_recording", lambda _self: None)
    monkeypatch.setattr(context.JobContext, "canonical_path", lambda _self: _input(tmp_path).path)
    monkeypatch.setattr(context.jobs_repo, "lock", lambda *_: job)
    monkeypatch.setattr(language, "model_run", lambda *_: nullcontext((runner, 7)))
    monkeypatch.setattr(language.media_audio, "read_mono", lambda *_: np.zeros(16000, np.float32))
    with pytest.raises(JobCancelled):
        language.run_transcription(ctx)
    assert ("DELETE", "/api/files/f-1") in fake.calls
