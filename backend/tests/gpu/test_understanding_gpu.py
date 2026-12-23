"""The understanding runners on real weights in the GPU worker, offline (understanding plan A3 and
section 6): each loads from the store, gives output of the right shape and range, and stays within
its declared VRAM. Run: `docker compose exec celery-gpu-worker pytest -m gpu --timeout=900`.

Samples come from scripts/download-samples.py; the synthetic-speech and Thai clips are lane B's
additions (`synthetic/kokoro_speech.wav`, `language/udhr_th.wav`).
"""

from __future__ import annotations

from collections.abc import Iterator

import numpy as np
import pytest

from app.analysis.language_routing import vote, window_plan
from app.ml import catalog
from app.ml.runtime import (
    AudioEmbedder,
    AudioLanguageModel,
    LanguageIdentifier,
    QualityScorer,
    SpoofDetector,
)
from app.sound import audio
from tests.gpu.test_runners_gpu import runner_for
from tests.samples import sample

pytestmark = pytest.mark.gpu


def within_budget(key: str) -> Iterator[object]:
    """runner_for, plus the check that the peak stayed within the declared vram_gb."""
    import torch

    for runner in runner_for(key):
        yield runner
        peak_gb = torch.cuda.max_memory_allocated() / 2**30
        assert peak_gb <= catalog.BY_KEY[key].vram_gb, f"{key} peaked at {peak_gb:.2f} GB"


def speech(rel: str, sr: int = 16000) -> np.ndarray:
    return audio.read_mono(sample(rel), sr)


def test_language_of_english_and_german_and_the_boundary_between() -> None:
    for runner in within_budget(catalog.LANGUAGE_KEY):
        assert isinstance(runner, LanguageIdentifier)
        en, de = speech("diarization/english_speech.wav"), speech("diarization/german_speech.wav")
        assert runner.identify(en).language == "en"
        assert runner.identify(de).language == "de"
        both = np.concatenate([en, de])
        boundary = en.size / 16000
        seg = [(0.0, both.size / 16000)]
        scored = [
            (a, b, runner.identify(both[int(a * 16000) : int(b * 16000)]).scores)
            for a, b in window_plan(seg)
        ]
        spans = vote(seg, scored)
        assert [s.language for s in spans][:2] == ["en", "de"]
        assert abs(spans[0].end_s - boundary) <= 1.0


def test_clap_ranks_the_described_sound_first() -> None:
    for runner in within_budget(catalog.CLAP_KEY):
        assert isinstance(runner, AudioEmbedder)
        sr = runner.sample_rate
        cat = audio.read_mono(sample("yamnet/cat_meow.wav"), sr)[: 10 * sr]
        horn = audio.read_mono(sample("sam_audio/car_horn.wav"), sr)[: 10 * sr]
        clips = runner.embed_audio([cat, horn])
        texts = runner.embed_text(["A cat meows.", "A car horn honks."])
        assert clips.shape == (2, runner.dim) == (2, 960)
        assert np.allclose(np.linalg.norm(clips, axis=1), 1.0, atol=1e-3)
        sims = texts @ clips.T
        assert sims[0, 0] > sims[0, 1] and sims[1, 1] > sims[1, 0]


def test_speech_mos_drops_with_cafe_noise() -> None:
    for runner in within_budget(catalog.MOS_KEY):
        assert isinstance(runner, QualityScorer)
        clean = speech("diarization/english_speech.wav")
        noise = speech("sam_audio/coffee_shop_ambience.wav")
        noise = np.resize(noise, clean.size)
        gain = np.sqrt(np.mean(clean**2) / (np.mean(noise**2) * 10 ** (5 / 10)))
        noisy = (clean + gain * noise).astype(np.float32)
        good = runner.score(clean, speech=True).speech_mos
        bad = runner.score(noisy, speech=True).speech_mos
        assert good is not None and bad is not None and 1.0 <= bad < good <= 5.0


def test_aesthetics_give_four_axes_in_range() -> None:
    for runner in within_budget(catalog.AESTHETICS_KEY):
        assert isinstance(runner, QualityScorer)
        out = runner.score(speech("diarization/english_speech.wav"), speech=True)
        for value in (out.pq, out.pc, out.ce, out.cu):
            assert value is not None and 0.0 <= value <= 10.5


@pytest.mark.parametrize("key", catalog.ANTISPOOF_KEYS)
def test_spoof_scores_rank_the_synthetic_clip_above_real_speech(key: str) -> None:
    for runner in within_budget(key):
        assert isinstance(runner, SpoofDetector)
        step = int(runner.window_s * runner.sample_rate)

        def score(rel: str, detector: SpoofDetector = runner, size: int = step) -> float:
            return detector.score(speech(rel)[:size]).score

        real = [
            score(rel)
            for rel in (
                "diarization/english_speech.wav",
                "diarization/german_speech.wav",
                "diarization/two_speakers.wav",
            )
        ]
        fake = score("synthetic/kokoro_speech.wav")
        assert all(0.0 <= s <= 1.0 for s in [*real, fake])
        assert fake > max(real)
        assert sum(s < 0.8 for s in real) >= 2


def test_voxtral_captions_and_counts_speakers() -> None:
    """On a card whose budget is below Voxtral's size, what the worker does is refuse to load it,
    and that is what is checked there."""
    spec = catalog.BY_KEY[catalog.VOXTRAL_KEY]
    registry = catalog.registry()
    if catalog.vram_shortfall(spec, {"budget_mb": int(registry.budget_gb * 1024)}):
        refusal = rf"{spec.vram_gb:.1f} GB needed but only .* GB budget is free"
        with pytest.raises(MemoryError, match=refusal), registry.use(spec.key):
            pytest.fail("the registry loaded a model above its budget")
    else:
        for runner in within_budget(spec.key):
            assert isinstance(runner, AudioLanguageModel)
            caption = runner.generate(
                speech("diarization/english_speech.wav"), "Describe this.", ""
            )
            assert any(w in caption.lower() for w in ("speech", "speak", "man", "country"))
            answer = runner.generate(
                speech("diarization/two_speakers.wav"),
                "How many people speak? Answer with a number.",
                "",
            )
            assert "2" in answer or "two" in answer.lower()
