"""End-to-end helpers: the running stack over HTTP, the samples from scripts/download-samples.py,
and fixtures generated with ffmpeg and numpy (no committed audio).

Run inside the backend container: `pytest -m e2e --timeout=900`. OPENAUDIO_E2E_URL (default
http://localhost:8080) and SAMPLES_DIR (default /app/samples) point at the stack and samples.
"""

from __future__ import annotations

import os
import tempfile
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
import soundfile as sf

from tests.samples import sample

__all__ = ["sample"]

BASE = os.environ.get("OPENAUDIO_E2E_URL", "http://localhost:8080")
TERMINAL = {"succeeded", "failed", "cancelled", "skipped"}


class Api:
    def __init__(self, client: httpx.Client) -> None:
        self.http = client
        self.uploaded: list[str] = []

    def get(self, path: str, **kw: Any) -> Any:
        resp = self.http.get(path, **kw)
        assert resp.status_code == 200, f"GET {path}: {resp.status_code} {resp.text}"
        return resp.json()

    def post(self, path: str, expect: int = 202, **kw: Any) -> Any:
        resp = self.http.post(path, **kw)
        assert resp.status_code == expect, f"POST {path}: {resp.status_code} {resp.text}"
        return resp.json() if resp.content else None

    def upload(
        self, path: Path, *, analyze: bool = False, collection_id: str | None = None
    ) -> dict[str, Any]:
        """Upload a copy made unique by a few ms of trailing silence, so uploads never dedupe
        into a recording another test has already changed."""
        path = unique_copy(path)
        data = {"analyze": str(analyze).lower()}
        if collection_id:
            data["collection_id"] = collection_id
        with path.open("rb") as fh:
            body = self.post(
                "/api/v1/recordings",
                files={"file": (path.name, fh)},
                data=data,
            )
        self.uploaded.append(body["recording"]["id"])
        job = self.wait(body["job"]["id"])
        assert job["status"] == "succeeded", job
        return dict(self.get(f"/api/v1/recordings/{body['recording']['id']}"))

    def wait(self, job_id: str, timeout_s: float = 900) -> dict[str, Any]:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            job: dict[str, Any] = self.get(f"/api/v1/jobs/{job_id}")
            if job["status"] in TERMINAL:
                return job
            time.sleep(1.0)
        raise AssertionError(f"job {job_id} did not finish in {timeout_s} s")

    def verify(self, recording_id: str, timeout_s: float = 120) -> dict[str, Any]:
        """Queue the integrity check and poll it until it has a report."""
        path = f"/api/v1/recordings/{recording_id}/verify"
        check = self.post(path)
        deadline = time.monotonic() + timeout_s
        while check["status"] == "pending" and time.monotonic() < deadline:
            time.sleep(0.5)
            check = self.get(f"{path}/{check['check_id']}")
        assert check["status"] == "done", check
        return dict(check["report"])

    def run(self, path: str, body: dict[str, Any], timeout_s: float = 900) -> dict[str, Any]:
        job = self.wait(self.post(path, json=body)["id"], timeout_s)
        assert job["status"] == "succeeded", job
        return job

    def annotations(self, recording_id: str, layer: str) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        cursor = None
        while True:
            params = {"layer": layer, "limit": 200, **({"cursor": cursor} if cursor else {})}
            page = self.get(f"/api/v1/recordings/{recording_id}/annotations", params=params)
            items += page["items"]
            cursor = page["next_cursor"]
            if not cursor:
                return items


@pytest.fixture(scope="session")
def api() -> Iterator[Api]:
    with httpx.Client(base_url=BASE, timeout=120) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 200, f"the stack is not ready: {ready.text}"
        api = Api(client)
        yield api
        # The tests run against a live library: take out what they put in.
        for recording_id in api.uploaded:
            client.delete(f"/api/v1/recordings/{recording_id}")


def mix(speech: Path, noise: Path, snr_db: float, dest: Path) -> Path:
    """Speech plus noise at a given SNR, at the speech's rate and length."""
    s, sr = sf.read(speech, dtype="float32", always_2d=True)
    n, nsr = sf.read(noise, dtype="float32", always_2d=True)
    s, n = s.mean(axis=1), n.mean(axis=1)
    if nsr != sr:
        import soxr

        n = soxr.resample(n, nsr, sr)
    n = np.resize(n, s.size)
    gain = np.sqrt(np.mean(s**2) / (np.mean(n**2) * 10 ** (snr_db / 10) + 1e-12))
    sf.write(dest, np.clip(s + gain * n, -1, 1), sr)
    return dest


def unique_copy(path: Path) -> Path:
    if path.suffix.lower() not in (".wav", ".flac"):
        return path
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    extra = np.zeros((1 + uuid.uuid4().int % 400, data.shape[1]), dtype=np.float32)
    dest = Path(tempfile.mkdtemp(prefix="e2e-")) / path.name
    sf.write(dest, np.concatenate([data, extra]), sr)
    return dest


def padded(path: Path, before_s: float, after_s: float, dest: Path) -> Path:
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    out = np.concatenate([np.zeros(int(before_s * sr)), mono, np.zeros(int(after_s * sr))])
    sf.write(dest, out.astype(np.float32), sr)
    return dest
