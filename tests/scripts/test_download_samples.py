"""The sample downloader: pinned hashes, licences recorded, nothing kept on failure."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import httpx
from loading import load_script

samples = load_script("download-samples.py")


def sample(path: str, sha256: str | None = None):
    digest = sha256 or hashlib.sha256(b"audio").hexdigest()
    return samples.Sample(path, "https://host/a.wav", digest, "CC0", "test")


def client() -> httpx.Client:
    handler = httpx.MockTransport(lambda _: httpx.Response(200, content=b"audio"))
    return httpx.Client(transport=handler)


def test_installs_the_file_and_records_its_licence(tmp_path: Path) -> None:
    errors = samples.download_all(client(), tmp_path, (sample("kind/a.wav"),))

    assert errors == []
    assert (tmp_path / "kind/a.wav").read_bytes() == b"audio"
    recorded = json.loads((tmp_path / "manifest.json").read_text())["samples"]
    assert [(r["path"], r["licence"]) for r in recorded] == [("kind/a.wav", "CC0")]


def test_a_changed_source_is_refused_and_leaves_nothing(tmp_path: Path) -> None:
    errors = samples.download_all(client(), tmp_path, (sample("kind/a.wav", "0" * 64),))

    assert len(errors) == 1
    assert "pinned" in errors[0]
    assert list((tmp_path / "kind").iterdir()) == []
    assert json.loads((tmp_path / "manifest.json").read_text())["samples"] == []


def test_every_listed_sample_is_pinned_and_licensed() -> None:
    assert len({s.path for s in samples.SAMPLES}) == len(samples.SAMPLES)
    for entry in samples.SAMPLES:
        assert len(entry.sha256) == 64, entry.path
        assert entry.licence, entry.path
        assert entry.url.startswith("https://"), entry.path


def test_the_understanding_checks_have_a_synthetic_and_a_thai_sample() -> None:
    by_path = {s.path: s for s in samples.SAMPLES}

    assert by_path["synthetic/vits_speech.wav"].licence.startswith("CC BY-SA 4.0")
    assert "Apache-2.0" in by_path["language/udhr_th.wav"].licence
