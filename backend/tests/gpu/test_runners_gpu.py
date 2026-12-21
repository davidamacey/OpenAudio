"""Every runner on real weights in the GPU worker (offline): it loads from the store, returns sane
output, and its peak VRAM and load time are written to GPU_REPORT (default in the temp folder)
for the docs. Run: `docker compose exec celery-gpu-worker pytest -m gpu --timeout=900`."""

from __future__ import annotations

import json
import os
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest

from app.core.config import get_settings
from app.ml import catalog
from app.ml.runtime import (
    AudioInput,
    Diarizer,
    EmotionClassifier,
    EventTagger,
    Separator,
    Transcriber,
)
from app.sound import audio
from tests.samples import sample

pytestmark = pytest.mark.gpu
REPORT = Path(os.environ.get("GPU_REPORT", Path(tempfile.gettempdir()) / "openaudio-gpu.json"))


@pytest.fixture(scope="module", autouse=True)
def offline() -> None:
    assert os.environ.get("HF_HUB_OFFLINE") == "1", "GPU tests must run with HF_HUB_OFFLINE=1"


def _record(key: str, **values: float) -> None:
    data = json.loads(REPORT.read_text()) if REPORT.exists() else {}
    data[key] = {**data.get(key, {}), **values}
    REPORT.write_text(json.dumps(data, indent=2))


def runner_for(key: str) -> Iterator[object]:
    import torch

    spec = catalog.BY_KEY[key]
    runner = spec.runner(get_settings())
    torch.cuda.reset_peak_memory_stats()
    started = time.monotonic()
    runner.load()
    _record(key, load_s=round(time.monotonic() - started, 2))
    yield runner
    _record(key, peak_vram_gb=round(torch.cuda.max_memory_allocated() / 2**30, 2))
    runner.unload()


def test_diarization_two_speakers_with_embeddings() -> None:
    for runner in runner_for("pyannote/speaker-diarization-community-1"):
        assert isinstance(runner, Diarizer)
        audio16 = audio.read_mono(sample("diarization/two_speakers.wav"), 16000)
        result = runner.diarize(audio16, num_speakers=None, min_speakers=None, max_speakers=None)
        assert len({t.speaker for t in result.turns}) == 2
        assert all(len(v) == 256 for v in result.embeddings.values())


def test_ced_tags_a_cat() -> None:
    for runner in runner_for("mispeech/ced-base"):
        assert isinstance(runner, EventTagger)
        clip = audio.read_mono(sample("yamnet/cat_meow.wav"), 16000)[: 16000 * 10]
        probs = runner.tag_window(clip)
        top = max(probs, key=lambda k: probs[k])
        assert "cat" in top.lower() or "meow" in top.lower(), top


def test_emotion_returns_a_known_class() -> None:
    for runner in runner_for("emotion2vec/emotion2vec_plus_large"):
        assert isinstance(runner, EmotionClassifier)
        emo = runner.classify(audio.read_mono(sample("diarization/english_speech.wav"), 16000))
        assert emo.label in {
            "angry",
            "disgusted",
            "fearful",
            "happy",
            "neutral",
            "other",
            "sad",
            "surprised",
        }


@pytest.mark.parametrize("key", ["nvidia/parakeet-tdt-0.6b-v3", "openai/whisper-large-v3-turbo"])
def test_transcribers_give_word_times(key: str) -> None:
    for runner in runner_for(key):
        assert isinstance(runner, Transcriber)
        path = sample("diarization/english_speech.wav")
        out = runner.transcribe(AudioInput(audio.read_mono(path, 16000), path, "en"))
        words = [w for s in out.segments for w in s.words]
        assert len(words) >= 15
        assert all(w.end_s > w.start_s for w in words)
        assert "country" in " ".join(w.word.lower() for w in words)


@pytest.mark.parametrize("key", ["facebook/sam-audio-small", "facebook/sam-audio-base"])
def test_sam_separates_and_reports_vram(key: str) -> None:
    for runner in runner_for(key):
        assert isinstance(runner, Separator)
        clip = audio.read_mono(sample("sam_audio/car_horn.wav"), runner.sample_rate)
        clip = clip[: int(runner.chunk_s * runner.sample_rate)]
        out = runner.separate(clip, "car horn")
        assert out.target.size > 0 and np.isfinite(out.target).all()
        assert out.residual.size > 0
