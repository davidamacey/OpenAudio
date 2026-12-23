"""Plan 6 rows: Labels, Export / import, Jobs, Collections, Tool API."""

from __future__ import annotations

import io
import os
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest

from tests.e2e.conftest import BASE, TERMINAL, Api, padded, sample

pytestmark = pytest.mark.e2e
FORMATS = ["rttm", "audacity", "csv", "json", "srt", "vtt", "textgrid"]


def _labels(api: Api, rec_id: str, layer: str) -> list[tuple[float, float, str]]:
    return sorted(
        (round(a["start_s"], 3), round(a["end_s"], 3), a["label"] or "")
        for a in api.annotations(rec_id, layer)
    )


def test_label_editing_survives_and_marks_sources(api: Api) -> None:
    rec = api.upload(sample("diarization/english_speech.wav"))
    rid = rec["id"]
    made = api.post(
        f"/api/v1/recordings/{rid}/annotations",
        expect=201,
        json={"start_s": 1, "end_s": 3, "label": "intro"},
    )
    moved = api.http.patch(f"/api/v1/annotations/{made['id']}", json={"start_s": 0.5}).json()
    assert moved["start_s"] == 0.5 and moved["source"] == "human"
    left, right = api.post(
        f"/api/v1/annotations/{made['id']}/split", expect=200, json={"at_s": 2.0}
    )
    merged = api.post(
        "/api/v1/annotations/merge", expect=200, json={"ids": [left["id"], right["id"]]}
    )
    assert (merged["start_s"], merged["end_s"]) == (0.5, 3.0)
    api.post(
        "/api/v1/annotations/bulk",
        expect=200,
        json={"ids": [merged["id"]], "set": {"label": "opening"}},
    )
    assert _labels(api, rid, "label") == [(0.5, 3.0, "opening")]
    assert api.http.delete(f"/api/v1/annotations/{merged['id']}").status_code == 204
    assert _labels(api, rid, "label") == []


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_label_format_round_trips(api: Api, fmt: str) -> None:
    layer = {"rttm": "speaker", "srt": "transcript", "vtt": "transcript"}.get(fmt, "label")
    src = api.upload(sample("diarization/english_speech.wav"))
    for start, end, text in [(0.5, 2.0, "one"), (3.0, 4.25, "two words")]:
        api.post(
            f"/api/v1/recordings/{src['id']}/annotations",
            expect=201,
            json={"layer": layer, "start_s": start, "end_s": end, "label": text},
        )
    job = api.run(
        "/api/v1/exports",
        {"recording_ids": [src["id"]], "kind": "labels", "format": fmt, "layers": [layer]},
    )
    content = api.http.get(job["outputs"][0]["download_url"]).content
    dest = api.upload(sample("yamnet/cat_meow.wav"))
    files = {"file": (f"labels.{fmt}", content)}
    result = api.post(
        f"/api/v1/recordings/{dest['id']}/labels/import",
        expect=200,
        files=files,
        data={"format": fmt, "layer": layer},
    )
    assert result["imported"] == 2
    got = _labels(api, dest["id"], layer)
    want = _labels(api, src["id"], layer)
    assert [(a, b) for a, b, _ in got] == [(a, b) for a, b, _ in want]
    if fmt != "rttm":
        assert [t for *_, t in got] == [t for *_, t in want]


def test_audio_speaker_and_collection_exports(api: Api) -> None:
    rec = api.upload(sample("diarization/two_speakers.wav"))
    api.run(f"/api/v1/recordings/{rec['id']}/analyze", {"steps": ["diarization"]})
    region = api.run(
        "/api/v1/exports",
        {"recording_ids": [rec["id"]], "kind": "audio", "format": "mp3", "start_s": 1, "end_s": 4},
    )
    assert (
        api.http.get(region["outputs"][0]["download_url"]).headers["content-type"] == "audio/mpeg"
    )
    clips = api.run(
        "/api/v1/exports", {"recording_ids": [rec["id"]], "kind": "speaker_clips", "format": "zip"}
    )
    with zipfile.ZipFile(
        io.BytesIO(api.http.get(clips["outputs"][0]["download_url"]).content)
    ) as zf:
        assert (
            "clips.csv" in zf.namelist()
            and len({n.split("/")[0] for n in zf.namelist() if "/" in n}) == 2
        )
    coll = api.post("/api/v1/collections", expect=201, json={"name": f"e2e {rec['id'][:8]}"})
    api.post(f"/api/v1/collections/{coll['id']}/recordings", expect=200, json={"ids": [rec["id"]]})
    job = api.run(
        "/api/v1/exports", {"collection_id": coll["id"], "kind": "collection", "format": "zip"}
    )
    with zipfile.ZipFile(io.BytesIO(api.http.get(job["outputs"][0]["download_url"]).content)) as zf:
        names = set(zf.namelist())
    assert names == {f"{rec['id']}.flac", f"{rec['id']}.json", "collection.json"}


def _wait_for_steps(api: Api, job_id: str, timeout_s: float = 300) -> list[dict[str, Any]]:
    """The job's steps once all have ended, or as they are at the deadline. A cancelled parent ends
    at once, while a running step is `cancelling` until it next checks, between chunks."""
    deadline = time.monotonic() + timeout_s
    while True:
        steps: list[dict[str, Any]] = api.get(f"/api/v1/jobs/{job_id}")["steps"]
        if all(s["status"] in TERMINAL for s in steps) or time.monotonic() >= deadline:
            return steps
        time.sleep(1.0)


def test_cancel_retry_and_skipped_steps(api: Api) -> None:
    rec = api.upload(sample("diarization/two_speakers.wav"))
    job = api.post(
        f"/api/v1/recordings/{rec['id']}/analyze",
        json={"steps": ["diarization", "transcription", "emotion"]},
    )
    cancelled = api.post(f"/api/v1/jobs/{job['id']}/cancel", expect=200)
    assert cancelled["status"] == "cancelled"
    steps = _wait_for_steps(api, job["id"])
    assert steps and all(s["status"] in ("cancelled", "skipped", "succeeded") for s in steps), steps
    retried = api.post(f"/api/v1/jobs/{job['id']}/retry")
    assert retried["params"] == job["params"]
    assert api.wait(retried["id"])["status"] == "succeeded"


def test_cluster_proposes_identities_and_align_recovers_an_offset(api: Api, tmp_path: Path) -> None:
    a = api.upload(sample("diarization/english_speech.wav"))
    shifted = padded(sample("diarization/english_speech.wav"), 1.5, 0.0, tmp_path / "late.wav")
    b = api.upload(shifted)
    coll = api.post("/api/v1/collections", expect=201, json={"name": f"align {a['id'][:8]}"})
    api.post(
        f"/api/v1/collections/{coll['id']}/recordings", expect=200, json={"ids": [a["id"], b["id"]]}
    )
    for rid in (a["id"], b["id"]):
        api.run(f"/api/v1/recordings/{rid}/analyze", {"steps": ["diarization"]})
    cluster = api.run(f"/api/v1/collections/{coll['id']}/cluster", {"threshold": 0.6})
    assert cluster["result"]["clusters"] >= 1
    aligned = api.run(
        f"/api/v1/collections/{coll['id']}/align",
        {"method": "correlation", "reference_id": a["id"]},
    )
    # 1.5 s of extra lead-in means this track starts 1.5 s before the reference on the shared timeline.
    assert abs(aligned["result"]["offsets_s"][b["id"]] + 1.5) <= 0.01


def test_tool_api_with_token_off_and_on(api: Api) -> None:
    rec = api.upload(sample("diarization/english_speech.wav"))
    token = os.environ.get("API_TOKEN", "")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if token:
        assert httpx.get(f"{BASE}/v1/operations").status_code == 401
    ops = httpx.get(f"{BASE}/v1/operations", headers=headers).json()["operations"]
    assert {o["id"] for o in ops} >= {"clean", "label", "transcribe"}
    body = {
        "operation": "transcribe",
        "recording_id": rec["id"],
        "params": {"language": "en"},
        "wait_s": 120,
    }
    resp = httpx.post(f"{BASE}/v1/jobs", json=body, headers=headers, timeout=180)
    assert resp.status_code in (200, 202)
    job_id = resp.json()["job_id"]
    status = resp.json() if resp.status_code == 200 else None
    while status is None or status["status"] in ("queued", "running"):
        status = httpx.get(f"{BASE}/v1/jobs/{job_id}", headers=headers).json()
    assert status["status"] == "succeeded" and "Transcribed" in status["summary"]
    assert status["recording"]["url"].endswith(f"/r/{rec['id']}")
    with open(sample("yamnet/cat_meow.wav"), "rb") as fh:
        upload = httpx.post(
            f"{BASE}/v1/jobs",
            files={"file": ("cat.wav", fh)},
            data={"operation": "clean", "params": "{}", "wait_s": "0"},
            headers=headers,
        )
    assert upload.status_code == 202 and upload.json()["poll"].startswith("/v1/jobs/")
    feed = httpx.get(f"{BASE}/v1/status", headers=headers).json()
    assert all(m["kind"] == "audio-processing" for m in feed["models"])
