"""Plan 6 rows: Clean, Separate, and the owner's trim, split, redact and batch."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tests.e2e.conftest import Api, mix, padded, sample

pytestmark = pytest.mark.e2e


def _audio(api: Api, rec_id: str) -> tuple[np.ndarray, int]:
    data, sr = sf.read(
        io.BytesIO(api.http.get(f"/api/v1/recordings/{rec_id}/audio").content), always_2d=True
    )
    return data.mean(axis=1), sr


def _db(x: np.ndarray) -> float:
    return float(20 * np.log10(np.sqrt(np.mean(x**2)) + 1e-9))


def test_clean_lowers_the_noise_floor_and_the_child_can_be_analysed(
    api: Api, tmp_path: Path
) -> None:
    speech = padded(sample("diarization/english_speech.wav"), 2.0, 0.0, tmp_path / "s.wav")
    noisy = mix(speech, sample("sam_audio/coffee_shop_ambience.wav"), 5.0, tmp_path / "noisy.wav")
    rec = api.upload(noisy)
    job = api.run(f"/api/v1/recordings/{rec['id']}/clean", {"strength": 1.0})
    child_id = job["outputs"][0]["recording_id"]
    child = api.get(f"/api/v1/recordings/{child_id}")
    assert child["derivation"] == "cleaned" and child["parent_id"] == rec["id"]
    assert abs(child["duration_s"] - rec["duration_s"]) <= 0.01
    before, sr = _audio(api, rec["id"])
    after, _ = _audio(api, child_id)
    window = slice(int(0.2 * sr), int(1.8 * sr))  # the leading noise-only stretch
    assert _db(before[window]) - _db(after[window]) >= 10
    api.run(f"/api/v1/recordings/{child_id}/analyze", {"steps": ["vad"]})


@pytest.mark.parametrize("size", ["small", "base"])
def test_separate_gives_stem_and_residual(api: Api, size: str) -> None:
    rec = api.upload(sample("sam_audio/car_horn.wav"))
    job = api.run(
        f"/api/v1/recordings/{rec['id']}/separate",
        {"prompt": "car horn", "size": size, "keep_residual": True},
    )
    kinds = sorted(
        api.get(f"/api/v1/recordings/{o['recording_id']}")["derivation"] for o in job["outputs"]
    )
    assert kinds == ["residual", "stem"]
    for out in job["outputs"]:
        data, _ = _audio(api, out["recording_id"])
        assert data.size > 0 and np.isfinite(data).all()
    models = {m["key"]: m for m in api.get("/api/v1/models")}
    assert models[f"facebook/sam-audio-{size}"]["state"] in ("loaded", "idle")


def test_trim_split_and_redact_make_children(api: Api, tmp_path: Path) -> None:
    fixture = padded(sample("diarization/english_speech.wav"), 4.0, 4.0, tmp_path / "p.wav")
    rec = api.upload(fixture)
    trimmed = api.run(f"/api/v1/recordings/{rec['id']}/trim", {"edges": True, "max_pause_s": 1.0})
    child = api.get(f"/api/v1/recordings/{trimmed['outputs'][0]['recording_id']}")
    assert child["derivation"] == "trimmed" and child["duration_s"] < rec["duration_s"] - 6
    split = api.run(
        f"/api/v1/recordings/{rec['id']}/split", {"min_pause_s": 0.3, "min_clip_s": 0.5}
    )
    assert len(split["outputs"]) >= 2
    assert all(
        api.get(f"/api/v1/recordings/{o['recording_id']}")["derivation"] == "excerpt"
        for o in split["outputs"]
    )
    redacted = api.run(
        f"/api/v1/recordings/{rec['id']}/redact",
        {"ranges": [{"start_s": 5.0, "end_s": 6.0}], "mode": "mute"},
    )
    data, sr = _audio(api, redacted["outputs"][0]["recording_id"])
    assert np.abs(data[int(5.1 * sr) : int(5.9 * sr)]).max() < 1e-3


def test_batch_analyzes_several_recordings(api: Api) -> None:
    ids = [
        api.upload(sample(p))["id"]
        for p in ("diarization/english_speech.wav", "yamnet/cat_meow.wav")
    ]
    job = api.post(
        "/api/v1/batch",
        json={"recording_ids": ids, "operation": "analyze", "params": {"steps": ["vad"]}},
    )
    done = api.wait(job["id"])
    assert done["status"] == "succeeded" and done["summary"] == "2 of 2 recordings done."
