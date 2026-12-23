"""End-to-end helpers: the running stack over HTTP, the samples from scripts/download-samples.py,
and fixtures generated with ffmpeg and numpy (no committed audio).

Run inside the backend container: `pytest -m e2e --timeout=900`. OPENAUDIO_E2E_URL (default
http://localhost:8080) and SAMPLES_DIR (default /app/samples) point at the stack and samples.

The tests run against a live library, so they make recordings, collections and identities only
through `Api`, which takes them out again when the session ends.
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
        self.collections: list[str] = []
        self.identities: list[str] = []
        # Identities the library already held: never deleted.
        self.identities_before = self.identity_ids()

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

    def tool_upload(
        self, path: Path, data: dict[str, str], headers: dict[str, str]
    ) -> dict[str, Any]:
        """A multipart `/v1/jobs` submission of a unique copy, so the recording it makes is new."""
        path = unique_copy(path)
        with path.open("rb") as fh:
            body = self.post(
                "/v1/jobs", files={"file": (path.name, fh)}, data=data, headers=headers
            )
        job = self.get(f"/v1/jobs/{body['job_id']}", headers=headers)
        self.uploaded.append(job["recording"]["id"])
        return dict(body)

    def collection(self, name: str) -> str:
        made = self.post("/api/v1/collections", expect=201, json={"name": name})
        self.collections.append(made["id"])
        return str(made["id"])

    def identity(self, name: str, speaker_ids: list[str]) -> str:
        made = self.post(
            "/api/v1/identities", expect=201, json={"name": name, "speaker_ids": speaker_ids}
        )
        self.identities.append(made["id"])
        return str(made["id"])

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

    def pages(self, path: str, **params: Any) -> list[dict[str, Any]]:
        """Every item of a cursor-paged list."""
        items: list[dict[str, Any]] = []
        cursor = None
        while True:
            query = {**params, "limit": 200, **({"cursor": cursor} if cursor else {})}
            page = self.get(path, params=query)
            items += page["items"]
            cursor = page["next_cursor"]
            if not cursor:
                return items

    def annotations(self, recording_id: str, layer: str) -> list[dict[str, Any]]:
        return self.pages(f"/api/v1/recordings/{recording_id}/annotations", layer=layer)

    def identity_ids(self) -> set[str]:
        return {i["id"] for i in self.pages("/api/v1/identities")}

    def _identities_of_uploads(self) -> set[str]:
        """Identities on the speakers of the tests' own recordings (grouping a collection makes
        them too), other than those the library already held."""
        found: set[str] = set()
        for recording_id in self.uploaded:
            resp = self.http.get(f"/api/v1/recordings/{recording_id}/speakers")
            if resp.status_code == 200:
                found |= {s["identity"]["id"] for s in resp.json() if s["identity"]}
        return found - self.identities_before

    def cleanup(self) -> None:
        """Delete what the tests made; identities first, while the speakers still name them."""
        identities = self._identities_of_uploads() | set(self.identities)
        paths = [
            *(f"/api/v1/identities/{i}" for i in identities),
            *(f"/api/v1/collections/{i}" for i in self.collections),
            # Versions made from a recording go with it.
            *(f"/api/v1/recordings/{i}" for i in self.uploaded),
        ]
        left = []
        for path in paths:
            status = self.http.delete(path).status_code
            if status not in (204, 404):  # 404: a test deleted it itself
                left.append(f"{path}: {status}")
        assert not left, f"left in the library: {left}"


@pytest.fixture(scope="session")
def api() -> Iterator[Api]:
    with httpx.Client(base_url=BASE, timeout=120) as client:
        ready = client.get("/health/ready")
        assert ready.status_code == 200, f"the stack is not ready: {ready.text}"
        api = Api(client)
        yield api
        api.cleanup()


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
