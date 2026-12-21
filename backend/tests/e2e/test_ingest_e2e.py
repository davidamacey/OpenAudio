"""Plan 6 rows: Ingest; URL import and delete."""

from __future__ import annotations

import io
import shutil
import subprocess
from pathlib import Path

import pytest
import soundfile as sf

from app.sound import ffmpeg
from tests.e2e.conftest import Api, sample

pytestmark = pytest.mark.e2e
FFMPEG = shutil.which("ffmpeg") or "/usr/bin/ffmpeg"

ENCODE = {
    "wav": [],
    "flac": [],
    "mp3": ["-c:a", "libmp3lame"],
    "ogg": ["-c:a", "libvorbis"],
    "m4a": ["-c:a", "aac"],
    "aac": ["-c:a", "aac", "-f", "adts"],
    "mp4": [
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=64x64:rate=10",
        "-shortest",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
    ],
    "mkv": [
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=64x64:rate=10",
        "-shortest",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
    ],
    "webm": [
        "-f",
        "lavfi",
        "-i",
        "testsrc=size=64x64:rate=10",
        "-shortest",
        "-c:v",
        "libvpx-vp9",
        "-c:a",
        "libopus",
    ],
}


@pytest.mark.parametrize("ext", sorted(ENCODE))
def test_every_format_reaches_ready_with_canonical_flac_peaks_and_range(
    api: Api, tmp_path: Path, ext: str
) -> None:
    src = tmp_path / f"jfk-{ext}.{ext}"
    args = [
        FFMPEG,
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-i",
        str(sample("diarization/english_speech.wav")),
    ]
    subprocess.run([*args, *ENCODE[ext], str(src)], check=True)
    # The source's length, not the encoded file's: ffprobe only estimates it for raw AAC.
    expected = ffmpeg.probe(sample("diarization/english_speech.wav")).duration_s
    rec = api.upload(src)
    assert rec["status"] == "ready" and rec["derivation"] == "original"
    assert expected is not None and abs(rec["duration_s"] - expected) <= 0.05
    audio = api.http.get(f"/api/v1/recordings/{rec['id']}/audio")
    assert audio.headers["content-type"] == "audio/flac"
    data, sr = sf.read(io.BytesIO(audio.content))
    assert abs(len(data) / sr - rec["duration_s"]) < 0.01
    ranged = api.http.get(f"/api/v1/recordings/{rec['id']}/audio", headers={"Range": "bytes=0-99"})
    assert ranged.status_code == 206 and len(ranged.content) == 100
    peaks = api.get(f"/api/v1/recordings/{rec['id']}/peaks")
    assert len(peaks["peaks"][0]) >= int(rec["duration_s"] * 10)
    assert api.post(f"/api/v1/recordings/{rec['id']}/verify", expect=200)["ok"] is True
    api.http.delete(f"/api/v1/recordings/{rec['id']}")


def test_a_private_url_is_refused(api: Api) -> None:
    """Redirect hops to private addresses are covered by tests/test_fetch.py (no internet here)."""
    resp = api.http.post(
        "/api/v1/recordings/import-url", json={"url": "http://127.0.0.1:8080/health"}
    )
    assert resp.status_code == 400 and resp.json()["code"] == "url_refused"


def test_delete_removes_the_recording_its_children_and_their_files(
    api: Api, tmp_path: Path
) -> None:
    rec = api.upload(sample("diarization/english_speech.wav"))
    job = api.run(f"/api/v1/recordings/{rec['id']}/trim", {"edges": True, "max_pause_s": 0.5})
    child = job["outputs"][0]["recording_id"]
    assert api.get(f"/api/v1/recordings/{child}")["parent_id"] == rec["id"]
    assert api.http.delete(f"/api/v1/recordings/{rec['id']}").status_code == 204
    assert api.http.get(f"/api/v1/recordings/{child}").status_code == 404
    assert api.http.get(f"/api/v1/recordings/{rec['id']}/audio").status_code == 404
