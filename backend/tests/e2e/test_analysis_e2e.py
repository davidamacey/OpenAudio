"""Plan 6 rows: VAD, Diarization, Speaker match, Events, Emotion, Transcription, Features."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from tests.e2e.conftest import Api, padded, sample

pytestmark = pytest.mark.e2e
FFMPEG = shutil.which("ffmpeg") or "/usr/bin/ffmpeg"


def analyze(api: Api, rec_id: str, steps: list[str], **options: object) -> dict:
    return api.run(f"/api/v1/recordings/{rec_id}/analyze", {"steps": steps, "options": options})


def voiced_frames(path: Path, frame_s: float = 0.03) -> list[tuple[float, float]]:
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    mono = data.mean(axis=1)
    n = int(frame_s * sr)
    frames = []
    for i in range(0, mono.size - n, n):
        rms = float(np.sqrt(np.mean(mono[i : i + n] ** 2)))
        if 20 * np.log10(rms + 1e-9) > -35:
            frames.append((i / sr, (i + n) / sr))
    return frames


def test_vad_covers_known_speech_and_a_rerun_keeps_the_count(api: Api, tmp_path: Path) -> None:
    fixture = padded(sample("diarization/english_speech.wav"), 3.0, 3.0, tmp_path / "padded.wav")
    rec = api.upload(fixture)
    analyze(api, rec["id"], ["vad"])
    regions = api.annotations(rec["id"], "speech")
    voiced = voiced_frames(fixture)
    covered = sum(
        1 for a, b in voiced if any(r["start_s"] <= a and b <= r["end_s"] for r in regions)
    )
    assert covered / len(voiced) >= 0.9
    assert all(r["start_s"] >= 2.5 for r in regions)
    analyze(api, rec["id"], ["vad"])
    assert len(api.annotations(rec["id"], "speech")) == len(regions)


def test_diarization_finds_two_speakers_and_keeps_hand_edits(api: Api) -> None:
    rec = api.upload(sample("diarization/two_speakers.wav"))
    analyze(api, rec["id"], ["diarization"])
    speakers = api.get(f"/api/v1/recordings/{rec['id']}/speakers")
    assert len(speakers) == 2 and all(s["has_embedding"] for s in speakers)
    assert api.annotations(rec["id"], "overlap"), "the sample has overlapping speech"
    turn = next(t for t in api.annotations(rec["id"], "speaker") if t["end_s"] - t["start_s"] > 0.5)
    edited = api.http.patch(
        f"/api/v1/annotations/{turn['id']}", json={"end_s": turn["end_s"] - 0.1}
    ).json()
    assert edited.get("source") == "model_edited", edited
    analyze(api, rec["id"], ["diarization"])
    after = {a["id"]: a for a in api.annotations(rec["id"], "speaker")}
    assert turn["id"] in after and after[turn["id"]]["source"] == "model_edited"
    assert sum(1 for a in after.values() if a["source"] == "model") >= 2


def test_the_same_voice_in_a_second_recording_ranks_its_identity_first(
    api: Api, tmp_path: Path
) -> None:
    first = api.upload(sample("diarization/english_speech.wav"))
    analyze(api, first["id"], ["diarization"])
    speaker = api.get(f"/api/v1/recordings/{first['id']}/speakers")[0]
    api.post(
        "/api/v1/identities",
        expect=201,
        json={"name": f"JFK e2e {first['id'][:8]}", "speaker_ids": [speaker["id"]]},
    )
    other = tmp_path / "jfk-again.flac"
    subprocess.run(
        [
            FFMPEG,
            "-nostdin",
            "-v",
            "error",
            "-y",
            "-i",
            str(sample("diarization/english_speech.wav")),
            "-af",
            "volume=0.6,atempo=1.02",
            str(other),
        ],
        check=True,
    )
    second = api.upload(other)
    analyze(api, second["id"], ["diarization"])
    spk2 = api.get(f"/api/v1/recordings/{second['id']}/speakers")[0]
    matches = api.get(f"/api/v1/speakers/{spk2['id']}/matches", params={"limit": 5})
    assert matches["identities"][0]["identity"]["name"].startswith("JFK e2e")


def test_events_tag_the_cat_with_audioset_names(api: Api) -> None:
    rec = api.upload(sample("yamnet/cat_meow.wav"))
    analyze(api, rec["id"], ["events"], event_threshold=0.1)
    events = api.annotations(rec["id"], "event")
    assert events and not any(re.fullmatch(r"class_\d+|\d+", e["label"]) for e in events)
    cats = [e for e in events if re.search(r"cat|meow|purr", e["label"], re.I)]
    assert cats and max(e["confidence"] for e in cats) >= 0.3


def test_emotion_labels_long_turns_and_skips_short_ones(api: Api) -> None:
    rec = api.upload(sample("diarization/two_speakers.wav"))
    analyze(api, rec["id"], ["diarization", "emotion"])
    turns = api.annotations(rec["id"], "speaker")
    emotions = api.annotations(rec["id"], "emotion")
    classes = {"angry", "disgusted", "fearful", "happy", "neutral", "other", "sad", "surprised"}
    assert emotions and all(e["label"] in classes for e in emotions)
    long_turns = [t for t in turns if t["end_s"] - t["start_s"] >= 0.5]
    assert len(emotions) >= len(long_turns)
    assert all(e["end_s"] - e["start_s"] >= 0.5 - 1e-6 for e in emotions)


def _wer(ref: str, hyp: str) -> float:
    r = re.findall(r"[a-z']+", ref.lower())
    h = re.findall(r"[a-z']+", hyp.lower())
    d = np.zeros((len(r) + 1, len(h) + 1), dtype=int)
    d[:, 0] = range(len(r) + 1)
    d[0, :] = range(len(h) + 1)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(
                d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (r[i - 1] != h[j - 1])
            )
    return d[len(r), len(h)] / max(1, len(r))


JFK = "And so, my fellow Americans, ask not what your country can do for you, ask what you can do for your country."


def test_english_transcript_words_and_speakers(api: Api) -> None:
    rec = api.upload(sample("diarization/english_speech.wav"))
    analyze(api, rec["id"], ["diarization", "transcription"], language="en")
    page = api.get(f"/api/v1/recordings/{rec['id']}/transcript")
    text = " ".join(seg["annotation"]["label"] for seg in page["items"])
    assert _wer(JFK, text) <= 0.15
    turns = api.annotations(rec["id"], "speaker")
    for seg in page["items"]:
        starts = [w["start_s"] for w in seg["words"]]
        assert starts == sorted(starts)
        for w in seg["words"]:
            assert w["speaker_id"] is not None
            assert any(
                t["start_s"] - 0.5 <= w["start_s"] and w["end_s"] <= t["end_s"] + 0.5 for t in turns
            )


@pytest.mark.parametrize(
    ("rel", "language", "model"),
    [
        ("diarization/german_speech.wav", "de", "nvidia/parakeet-tdt-0.6b-v3"),
        ("diarization/spanish_speech.wav", "es", "nvidia/parakeet-tdt-0.6b-v3"),
        ("diarization/chinese_speech.wav", "zh", "openai/whisper-large-v3-turbo"),
    ],
)
def test_languages_route_to_the_right_transcriber(
    api: Api, rel: str, language: str, model: str
) -> None:
    rec = api.upload(sample(rel))
    job = analyze(api, rec["id"], ["transcription"], language=language)
    assert job["steps"][0]["status"] == "succeeded"
    segs = api.annotations(rec["id"], "transcript")
    assert segs and segs[0]["model_key"] == model


def test_features_loudness_matches_ffmpeg(api: Api) -> None:
    rec = api.upload(sample("diarization/english_speech.wav"))
    job = analyze(api, rec["id"], ["features"])
    from app.sound import ffmpeg

    expected = ffmpeg.loudness(sample("diarization/english_speech.wav")).integrated_lufs
    step = api.get(f"/api/v1/jobs/{job['steps'][0]['id']}")
    assert expected is not None and abs(step["result"]["loudness_lufs"] - expected) <= 0.5
