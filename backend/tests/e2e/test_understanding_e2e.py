"""Understanding plan section 6 rows through the running stack: measures, search, quality, ask,
duplicates and clips, synthetic hint, language, and the /v1 surface.

Run in the backend container after the GPU grant: `pytest -m e2e --timeout=900`. Fixtures are built
from scripts/download-samples.py samples with numpy and ffmpeg; the synthetic clip
(`synthetic/kokoro_speech.wav`) is lane B's addition.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile as sf

from tests.e2e.conftest import Api, mix, padded, sample

pytestmark = pytest.mark.e2e
SR = 16000


def write(dest: Path, audio: np.ndarray, sr: int = SR) -> Path:
    sf.write(dest, audio.astype(np.float32), sr)
    return dest


def read(rel: str) -> np.ndarray:
    data, sr = sf.read(sample(rel), dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    if sr != SR:
        import soxr

        mono = soxr.resample(mono, sr, SR)
    return np.asarray(mono, dtype=np.float32)


def analyze(api: Api, rec_id: str, steps: list[str], **options: Any) -> dict[str, Any]:
    return api.run(
        f"/api/v1/recordings/{rec_id}/analyze", {"steps": steps, "options": options}, 1800
    )


def wait_for(check: Any, timeout_s: float = 600) -> Any:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        time.sleep(2.0)
    raise AssertionError("timed out waiting for the follow-up jobs")


# ---- spectrogram source and measures ------------------------------------------------------------


def test_excerpt_and_measures_of_a_tone(api: Api, tmp_path: Path) -> None:
    t = np.arange(SR * 40) / SR
    tone = sum(np.sin(2 * np.pi * 150 * k * t) / k for k in range(1, 8))
    rec = api.upload(write(tmp_path / "tone.wav", 0.2 * tone / np.max(np.abs(tone))))
    wav = api.http.get(f"/api/v1/recordings/{rec['id']}/excerpt", params={"start_s": 1, "end_s": 6})
    assert wav.status_code == 200 and wav.headers["content-type"] == "audio/wav"
    data, sr = sf.read(io.BytesIO(wav.content))
    assert abs(len(data) / sr - 5.0) < 0.01
    m = api.get(f"/api/v1/recordings/{rec['id']}/measure", params={"start_s": 2, "end_s": 7})
    assert abs(m["summary"]["f0_median_hz"] - 150.0) <= 2.0
    assert len(m["pitch_hz"]) == 500 and m["step_s"] == 0.01
    too_long = api.http.get(
        f"/api/v1/recordings/{rec['id']}/measure", params={"start_s": 0, "end_s": 31}
    )
    assert too_long.status_code == 413


def test_both_speakers_get_voice_stats(api: Api) -> None:
    rec = api.upload(sample("diarization/two_speakers.wav"))
    analyze(api, rec["id"], ["diarization", "voice"])
    speakers = api.get(f"/api/v1/recordings/{rec['id']}/speakers")
    assert len(speakers) == 2
    assert all(s["voice_stats"] and s["voice_stats"]["f0_median_hz"] for s in speakers)


# ---- search -------------------------------------------------------------------------------------


def test_search_by_description_and_by_example(api: Api, tmp_path: Path) -> None:
    gap = np.zeros(SR * 5, np.float32)
    cat, horn, talk = (
        read("yamnet/cat_meow.wav"),
        read("sam_audio/car_horn.wav"),
        read("diarization/english_speech.wav"),
    )
    mixed = np.concatenate([talk, gap, cat, gap, horn])
    cat_at = talk.size / SR + 5
    horn_at = cat_at + cat.size / SR + 5
    # Its own collection: whatever else the library holds must not outrank these.
    name = f"e2e search {time.time_ns()}"
    collection = api.post("/api/v1/collections", expect=201, json={"name": name})["id"]
    rec = api.upload(write(tmp_path / "scene.wav", mixed), collection_id=collection)
    other_cat = api.upload(
        padded(sample("yamnet/cat_meow.wav"), 3.0, 3.0, tmp_path / "cat.wav"),
        collection_id=collection,
    )
    for r in (rec, other_cat):
        analyze(api, r["id"], ["embed"])

    def top_ranges(q: str) -> list[tuple[str, float, float]]:
        found = api.get("/api/v1/search", params={"q": q, "limit": 10, "collection": collection})
        return [
            (hit["recording"]["id"], r["start_s"], r["end_s"])
            for hit in found["items"]
            for r in hit["ranges"]
        ][:3]

    assert any(
        rid == rec["id"] and a < cat_at + cat.size / SR and b > cat_at
        for rid, a, b in top_ranges("A cat meows.")
    )
    assert any(
        rid == rec["id"] and a < horn_at + horn.size / SR and b > horn_at
        for rid, a, b in top_ranges("A car horn honks.")
    )
    took = []
    for q in ("A dog barks.", "Rain on a window.", "A man speaks.", "Traffic.", "A bell rings."):
        started = time.monotonic()
        api.get("/api/v1/search", params={"q": q})
        took.append(time.monotonic() - started)
    assert sorted(took)[-1] < 2.0, f"search took {took} s with the worker warm"
    similar = api.post(
        "/api/v1/search/similar",
        expect=200,
        json={
            "recording_id": rec["id"],
            "start_s": cat_at,
            "end_s": cat_at + cat.size / SR,
            "limit": 5,
        },
    )
    assert similar["items"][0]["recording"]["id"] == other_cat["id"]


# ---- quality ------------------------------------------------------------------------------------


def test_noise_lowers_mos_and_clean_raises_it(api: Api, tmp_path: Path) -> None:
    speech = padded(sample("diarization/english_speech.wav"), 1.0, 1.0, tmp_path / "s.wav")
    noisy_path = mix(speech, sample("sam_audio/coffee_shop_ambience.wav"), 5.0, tmp_path / "n.wav")
    clean_rec, noisy = api.upload(speech), api.upload(noisy_path)
    for r in (clean_rec, noisy):
        analyze(api, r["id"], ["quality"])
    q_clean = api.get(f"/api/v1/recordings/{clean_rec['id']}/quality")["current"]
    q_noisy = api.get(f"/api/v1/recordings/{noisy['id']}/quality")["current"]
    assert q_noisy["speech_mos"] < q_clean["speech_mos"]
    for axis in ("pq", "pc", "ce", "cu"):
        assert 0 <= q_clean["aesthetics"][axis] <= 10.5
    job = api.run(f"/api/v1/recordings/{noisy['id']}/clean", {"strength": 1.0})
    child = job["outputs"][0]["recording_id"]
    scored = wait_for(
        lambda: (q := api.get(f"/api/v1/recordings/{child}/quality"))["delta"] and q, 900
    )
    assert scored["delta"]["speech_mos"] >= 0.3
    assert api.get(f"/api/v1/recordings/{child}")["speech_mos"] is not None


# ---- ask and captions ---------------------------------------------------------------------------


def test_ask_engines_answer_or_say_why_not(api: Api) -> None:
    engines = {e["engine"]: e for e in api.get("/api/v1/ask/engines")}
    rec = api.upload(sample("diarization/two_speakers.wav"))
    analyze(api, rec["id"], ["diarization", "transcription", "events"])
    if engines["listen"]["ready"]:
        caption = analyze(api, rec["id"], ["caption"])
        assert caption["status"] == "succeeded"
        captions = api.annotations(rec["id"], "caption")
        assert captions
        label = captions[0]["label"].lower()
        assert any(w in label for w in ("speech", "speak", "conversation", "talk"))
        out = api.post(
            f"/api/v1/recordings/{rec['id']}/ask",
            json={"question": "How many people speak?", "engine": "listen"},
        )
        job = api.wait(out["job"]["id"], 900)
        assert job["status"] == "succeeded", job
        assert "2" in job["result"]["answer"] or "two" in job["result"]["answer"].lower()
        assert job["summary"].startswith("AI answer from the audio")
    if engines["read"]["ready"]:
        out = api.post(
            f"/api/v1/recordings/{rec['id']}/ask",
            json={"question": "Is there a dog barking?", "engine": "read"},
        )
        job = api.wait(out["job"]["id"], 900)
        assert job["status"] == "succeeded", job
        assert job["summary"].startswith("AI answer from the analysis")
        page = api.get(f"/api/v1/recordings/{rec['id']}/questions")
        assert page["items"][0]["answer"]
    else:
        resp = api.http.post(
            "/v1/jobs",
            json={"operation": "ask", "recording_id": rec["id"], "params": {"question": "Who?"}},
        )
        assert resp.status_code == 409 and "TEXT_LLM_URL" in resp.json()["detail"]


# ---- duplicates and clips -----------------------------------------------------------------------


def _five_minutes() -> np.ndarray:
    parts = [
        read(rel)
        for rel in (
            "diarization/two_speakers.wav",
            "sam_audio/coffee_shop_ambience.wav",
            "diarization/english_speech.wav",
            "diarization/german_speech.wav",
            "diarization/spanish_speech.wav",
            "yamnet/cat_meow.wav",
            "sam_audio/car_horn.wav",
        )
    ]
    rng = np.random.default_rng(7)
    out: list[np.ndarray] = []
    while sum(p.size for p in out) < SR * 300:
        out.append(parts[int(rng.integers(len(parts)))] * float(rng.uniform(0.5, 1.0)))
    return np.concatenate(out)[: SR * 300]


def test_duplicates_and_clip_finding(api: Api, tmp_path: Path) -> None:
    long = write(tmp_path / "long.wav", _five_minutes())
    original = api.upload(long)
    mp3 = tmp_path / "copy.mp3"
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg is not None
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-ss", "1", "-i", str(long), "-b:a", "128k", str(mp3)],
        check=True,
        timeout=120,
    )
    copy = api.upload(mp3)
    unrelated = api.upload(sample("diarization/chinese_speech.wav"))

    def duplicate() -> dict[str, Any] | None:
        items = api.get(f"/api/v1/recordings/{copy['id']}/matches")["items"]
        return next((m for m in items if m["other"]["id"] == original["id"]), None)

    found = wait_for(duplicate)
    assert found["kind"] == "duplicate"
    assert abs((found["other_start_s"] - found["start_s"]) - 1.0) <= 0.1
    assert api.get(f"/api/v1/recordings/{copy['id']}")["duplicate_count"] >= 1
    assert api.get(f"/api/v1/recordings/{unrelated['id']}/matches")["items"] == []

    excerpt = _five_minutes()[SR * 180 : SR * 190]
    noise = np.random.default_rng(3).normal(size=excerpt.size).astype(np.float32)
    noise *= np.sqrt(np.mean(excerpt**2) / (np.mean(noise**2) * 10))  # 10 dB SNR
    clip = write(tmp_path / "clip.wav", excerpt + noise)
    with clip.open("rb") as fh:
        job = api.post("/api/v1/find-clip", files={"file": ("clip.wav", fh)})
    done = api.wait(job["id"])
    assert done["status"] == "succeeded", done
    hits = [m for m in done["result"]["matches"] if m["recording_id"] == original["id"]]
    # The long file repeats its parts, so the excerpt's first seconds occur elsewhere too.
    assert any(abs(h["start_s"] - 180.0) <= 0.5 for h in hits), hits
    assert done["outputs"][0]["format"] == "json"


# ---- synthetic hint -----------------------------------------------------------------------------


def test_the_synthetic_clip_scores_above_real_speech(api: Api) -> None:
    scores = {}
    for rel in (
        "synthetic/kokoro_speech.wav",
        "diarization/english_speech.wav",
        "diarization/german_speech.wav",
        "diarization/two_speakers.wav",
    ):
        rec = api.upload(sample(rel))
        job = analyze(api, rec["id"], ["diarization", "synthetic"])
        speakers = api.get(f"/api/v1/recordings/{rec['id']}/speakers")
        scores[rel] = max(s["synthetic_score"] or 0.0 for s in speakers)
        if scores[rel] >= 0.8:
            assert "treat this as a hint, not proof" in job["summary"]
    fake = scores.pop("synthetic/kokoro_speech.wav")
    assert fake > max(scores.values())
    assert sum(s < 0.8 for s in scores.values()) >= 2


# ---- language -----------------------------------------------------------------------------------


def test_language_per_segment_routes_transcription(api: Api, tmp_path: Path) -> None:
    en, de = read("diarization/english_speech.wav"), read("diarization/german_speech.wav")
    pause = np.zeros(SR // 2, np.float32)
    rec = api.upload(write(tmp_path / "en_de.wav", np.concatenate([en, pause, de])))
    analyze(api, rec["id"], ["vad", "language"])
    spans = api.annotations(rec["id"], "language")
    assert [s["label"] for s in spans] == ["en", "de"]
    assert abs(spans[0]["end_s"] - en.size / SR) <= 1.0
    job = analyze(api, rec["id"], ["transcription"])
    segments = api.annotations(rec["id"], "transcript")
    langs = {s["attrs"]["language"] for s in segments}
    assert langs == {"en", "de"}, job
    thai = api.upload(sample("language/udhr_th.wav"))
    analyze(api, thai["id"], ["transcription"])
    rows = api.annotations(thai["id"], "transcript")
    assert rows and all(r["attrs"]["model"] == "openai/whisper-large-v3-turbo" for r in rows)


# ---- /v1 ----------------------------------------------------------------------------------------


def test_v1_keeps_old_operations_and_adds_the_new(api: Api) -> None:
    ops = {o["id"] for o in api.get("/v1/operations")["operations"]}
    assert {"clean", "separate", "diarize", "transcribe", "tag", "emotion", "label"} <= ops
    assert {"describe", "ask", "quality", "languages", "synthetic", "voice", "find"} <= ops
    found = api.get("/v1/search", params={"q": "speech", "limit": 3})
    assert all(
        item["url"].split("?")[0].endswith(item["recording"]["id"]) for item in found["items"]
    )
