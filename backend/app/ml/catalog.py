"""The models OpenAudio runs (plan 3.4): where each lives in the read-only store, its licence and
VRAM, and the runner that loads it. Loading is offline: a missing file is reported, never fetched."""

from __future__ import annotations

import importlib.util
import json
import logging
import math
import shutil
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from redis.exceptions import RedisError

from app.core import redis_client
from app.core.config import Settings, get_settings
from app.db.enums import ModelTask
from app.ml.runtime import ModelRegistry, ModelRunner

log = logging.getLogger(__name__)

STATE_KEY = "openaudio:model-state"
GPU_KEY = "openaudio:gpu"


def hf_snapshot(settings: Settings, repo_id: str) -> Path | None:
    """The snapshot folder of a Hugging Face repo in HF_HUB_CACHE (`<store>/hub`), or None."""
    repo_dir = settings.model_store_dir / "hub" / f"models--{repo_id.replace('/', '--')}"
    ref = repo_dir / "refs" / "main"
    if ref.is_file():
        snap = repo_dir / "snapshots" / ref.read_text(encoding="utf-8").strip()
        if snap.is_dir():
            return snap
    snaps = sorted((repo_dir / "snapshots").glob("*")) if (repo_dir / "snapshots").is_dir() else []
    return snaps[-1] if snaps else None


@dataclass(frozen=True)
class ModelSpec:
    key: str
    task: ModelTask
    licence: str
    vram_gb: float
    present: Callable[[Settings], bool]
    factory: str  # "module:Class" under app.ml.runners
    device: str  # "cpu", "gpu" or "remote"
    capabilities: tuple[str, ...]
    best_for: str
    load_s: float

    def runner(self, settings: Settings) -> ModelRunner:
        import importlib

        module, cls = self.factory.split(":")
        runner: ModelRunner = getattr(importlib.import_module(f"app.ml.runners.{module}"), cls)(
            settings
        )
        return runner


def _file(attr: str) -> Callable[[Settings], bool]:
    def check(settings: Settings) -> bool:
        path: Path = getattr(settings, attr)
        return path.exists()

    return check


def _hub(repo_id: str) -> Callable[[Settings], bool]:
    return lambda settings: hf_snapshot(settings, repo_id) is not None


def _dpdfnet(settings: Settings) -> bool:
    return (settings.dpdfnet_dir / "dpdfnet2_48khz_hr.onnx").is_file()


def _opentranscribe(settings: Settings) -> bool:
    return settings.transcription_provider == "opentranscribe"


def _module(name: str) -> Callable[[Settings], bool]:
    """Weights or code that ship inside an image's Python packages (no store files)."""
    return lambda _settings: importlib.util.find_spec(name) is not None


def _text_llm(settings: Settings) -> bool:
    return bool(settings.text_llm_url)


def _olaf(_settings: Settings) -> bool:
    return shutil.which("olaf") is not None


def _packaged_gpu(_settings: Settings) -> bool:
    """Distill-MOS weights ship in its wheel in the GPU image; the API (no torch) cannot import it,
    so it trusts the image build."""
    return True


LANGUAGE_KEY = "speechbrain/lang-id-voxlingua107-ecapa"
CLAP_KEY = "laion/clap2-large-audioxl-s1B"
MOS_KEY = "distillmos"
AESTHETICS_KEY = "facebook/audiobox-aesthetics"
ANTISPOOF_KEYS = ("Speech-Arena-2025/DF_Arena_1B_V_1",)
VOXTRAL_KEY = "mistralai/Voxtral-Mini-3B-2507"
LISTEN_KEYS = (VOXTRAL_KEY,)
TEXT_LLM_KEY = "text-llm"
OLAF_KEY = "olaf"
VOICE_KEY = "praat-parselmouth"


SPECS: tuple[ModelSpec, ...] = (
    ModelSpec(
        "silero-vad-6",
        ModelTask.vad,
        "MIT",
        0.0,
        _file("silero_vad_path"),
        "silero:SileroVad",
        "cpu",
        ("speech-detection", "silence-trim", "split-at-pauses"),
        "Finding where people speak; trimming silence and cutting clips at pauses.",
        0.2,
    ),
    ModelSpec(
        "Ceva-IP/DPDFNet:dpdfnet2_48khz_hr",
        ModelTask.enhance,
        "Apache-2.0",
        0.0,
        _dpdfnet,
        "dpdfnet:DpdfnetEnhancer",
        "cpu",
        ("denoise", "speech-enhancement"),
        "Washing background noise out of speech at full 48 kHz quality, on the CPU.",
        0.5,
    ),
    ModelSpec(
        "pyannote/speaker-diarization-community-1",
        ModelTask.diarization,
        "CC-BY-4.0",
        2.0,
        _hub("pyannote/speaker-diarization-community-1"),
        "pyannote:PyannoteDiarizer",
        "gpu",
        ("diarization", "speaker-embeddings", "overlap-detection"),
        "Who spoke when, with a voice print per speaker for matching across recordings.",
        15.0,
    ),
    ModelSpec(
        "mispeech/ced-base",
        ModelTask.events,
        "Apache-2.0",
        1.0,
        _hub("mispeech/ced-base"),
        "ced:CedTagger",
        "gpu",
        ("sound-event-tagging", "labelling"),
        "Tagging non-speech sounds with the 527 AudioSet classes (dog, siren, music, ...).",
        8.0,
    ),
    ModelSpec(
        "emotion2vec/emotion2vec_plus_large",
        ModelTask.emotion,
        "emotion2vec model licence (see the model card)",
        2.0,
        _file("emotion2vec_dir"),
        "emotion:Emotion2Vec",
        "gpu",
        ("speech-emotion", "labelling"),
        "Labelling each speaker turn as angry, happy, neutral, sad and so on.",
        15.0,
    ),
    ModelSpec(
        "nvidia/parakeet-tdt-0.6b-v3",
        ModelTask.transcription,
        "CC-BY-4.0",
        3.0,
        _hub("nvidia/parakeet-tdt-0.6b-v3"),
        "parakeet:ParakeetTranscriber",
        "gpu",
        ("transcription", "word-timestamps"),
        "Fast transcription with word times in 25 European languages.",
        20.0,
    ),
    ModelSpec(
        "openai/whisper-large-v3-turbo",
        ModelTask.transcription,
        "MIT",
        5.0,
        _hub("openai/whisper-large-v3-turbo"),
        "whisper:WhisperTranscriber",
        "gpu",
        ("transcription", "word-timestamps", "multilingual"),
        "Transcription in about 100 languages when Parakeet does not cover the language.",
        20.0,
    ),
    ModelSpec(
        "opentranscribe",
        ModelTask.transcription,
        "service",
        0.0,
        _opentranscribe,
        "opentranscribe:OpenTranscribeClient",
        "remote",
        ("transcription", "word-timestamps"),
        "Transcription by the stack's OpenTranscribe service (TRANSCRIPTION_PROVIDER).",
        0.0,
    ),
    ModelSpec(
        "facebook/sam-audio-small",
        ModelTask.separation,
        "SAM License",
        3.5,
        _hub("facebook/sam-audio-small"),
        "sam:SamSmall",
        "gpu",
        ("separation", "text-prompted-isolation"),
        'Pulling one sound out of a mix by describing it ("car horn", "man speaking").',
        40.0,
    ),
    ModelSpec(
        "facebook/sam-audio-base",
        ModelTask.separation,
        "SAM License",
        5.0,
        _hub("facebook/sam-audio-base"),
        "sam:SamBase",
        "gpu",
        ("separation", "text-prompted-isolation"),
        "Higher-quality prompted separation when the GPU has room for it.",
        60.0,
    ),
    ModelSpec(
        LANGUAGE_KEY,
        ModelTask.language,
        "Apache-2.0",
        1.0,
        _hub(LANGUAGE_KEY),
        "speechbrain_lid:SpeechBrainLanguage",
        "gpu",
        ("language-identification", "language-per-segment"),
        "Which of 107 languages is spoken, second by second; routes transcription per language.",
        5.0,
    ),
    ModelSpec(
        CLAP_KEY,
        ModelTask.audio_embedding,
        "Apache-2.0",
        2.0,
        _hub(CLAP_KEY),
        "clap:Clap2Embedder",
        "gpu",
        ("audio-search", "text-to-audio-search", "similar-audio"),
        "Finding audio by describing it ('a dog barks near traffic') or by example.",
        15.0,
    ),
    ModelSpec(
        MOS_KEY,
        ModelTask.quality,
        "MIT",
        0.1,
        _packaged_gpu,
        "quality:DistillMos",
        "cpu",
        ("speech-quality", "mos"),
        "Speech quality as a 1 to 5 opinion score, before and after cleaning.",
        2.0,
    ),
    ModelSpec(
        AESTHETICS_KEY,
        ModelTask.quality,
        "CC-BY-4.0",
        1.0,
        _hub(AESTHETICS_KEY),
        "quality:AudioboxAesthetics",
        "gpu",
        ("audio-quality", "production-quality"),
        "Production quality, complexity, enjoyment and usefulness of any audio (1 to 10).",
        10.0,
    ),
    ModelSpec(
        ANTISPOOF_KEYS[0],
        ModelTask.antispoof,
        "non-commercial (see the model card)",
        6.0,
        _hub(ANTISPOOF_KEYS[0]),
        "antispoof:DfArena",
        "gpu",
        ("synthetic-speech-hint", "deepfake-detection"),
        "A hint that a voice may be synthetic; detectors are often wrong, so it is never proof.",
        20.0,
    ),
    ModelSpec(
        VOXTRAL_KEY,
        ModelTask.captioning,
        "Apache-2.0",
        10.5,
        _hub(VOXTRAL_KEY),
        "voxtral:VoxtralListener",
        "gpu",
        ("audio-captioning", "audio-question-answering"),
        "Hears up to 10 minutes of audio: captions it and answers questions about it.",
        40.0,
    ),
    ModelSpec(
        TEXT_LLM_KEY,
        ModelTask.captioning,
        "service",
        0.0,
        _text_llm,
        "text_llm:TextLlm",
        "remote",
        ("question-answering-from-analysis",),
        "Answers questions from the transcript, speakers, events and emotion (TEXT_LLM_URL).",
        0.0,
    ),
    ModelSpec(
        OLAF_KEY,
        ModelTask.fingerprint,
        "AGPL-3.0",
        0.0,
        _olaf,
        "tools:OlafFingerprinter",
        "cpu",
        ("duplicate-detection", "clip-finding"),
        "Finding duplicates, excerpts and a clip anywhere in the library (Shazam-like).",
        0.0,
    ),
    ModelSpec(
        VOICE_KEY,
        ModelTask.voice,
        "GPL-3.0",
        0.0,
        _module("parselmouth"),
        "tools:PraatVoice",
        "cpu",
        ("pitch", "formants", "voice-quality"),
        "Pitch, formants, HNR, jitter and shimmer per speaker and per selection (Praat).",
        0.0,
    ),
)
BY_KEY = {s.key: s for s in SPECS}


def transcriber_order(settings: Settings, language: str | None) -> list[str]:
    """Which transcribers to try, in order: OpenTranscribe when it is the configured provider;
    otherwise Parakeet for its 25 European languages, then Whisper turbo (other languages and a
    Parakeet that fails to load)."""
    if settings.transcription_provider == "opentranscribe":
        return ["opentranscribe"]
    from app.ml.runners.parakeet import LANGUAGES

    whisper = "openai/whisper-large-v3-turbo"
    if language is None or language.lower()[:2] in LANGUAGES:
        return ["nvidia/parakeet-tdt-0.6b-v3", whisper]
    return [whisper]


def _publish_state(key: str, state: str, busy: bool) -> None:
    """Tell the API what this worker has loaded (GET /models and /v1/status read it)."""
    try:
        client = redis_client.get_redis()
        client.hset(
            STATE_KEY, key, json.dumps({"state": state, "busy": busy, "since": int(time.time())})
        )
        publish_gpu()
    except (RedisError, OSError):
        log.warning("could not publish model state %s=%s", key, state)


def publish_gpu() -> None:
    """Report the GPU's memory and this worker's model budget; a process without a GPU reports
    nothing. The GPU worker also does it at start, so a model that cannot fit is not offered before
    the first job."""
    try:
        memory = _gpu_memory()
        if memory is not None:
            memory["budget_mb"] = int(registry().budget_gb * 1024)
            redis_client.get_redis().set(GPU_KEY, json.dumps(memory))
    except (RedisError, OSError, RuntimeError):  # RuntimeError: CUDA, e.g. a card already full
        log.warning("could not publish GPU memory", exc_info=True)


def _gpu_memory() -> dict[str, int] | None:
    try:
        import torch

        if not torch.cuda.is_available():
            return None
        free, total = torch.cuda.mem_get_info()
        return {"limit_mb": int(total // 2**20), "used_mb": int((total - free) // 2**20)}
    except ImportError:
        return None


def read_gpu(settings: Settings) -> dict[str, int]:
    """GPU memory and model budget last reported by the GPU worker; empty when unknown."""
    try:
        raw = redis_client.get_redis(settings.redis_url).get(GPU_KEY)
        return dict(json.loads(raw)) if raw else {}
    except (RedisError, OSError, ValueError):
        log.warning("could not read GPU memory from Redis")
        return {}


def vram_shortfall(spec: ModelSpec, gpu: Mapping[str, int]) -> str | None:
    """Why the GPU worker can never load this model, or None: it fits, needs no GPU, or no worker
    has reported a budget (`gpu` is `read_gpu`'s answer)."""
    budget_mb = gpu.get("budget_mb")
    if spec.device != "gpu" or budget_mb is None or spec.vram_gb * 1024 <= budget_mb:
        return None
    # Need rounded up and budget down, so the two never read as equal when the model does not fit.
    need, budget = math.ceil(spec.vram_gb * 100) / 100, math.floor(budget_mb / 1024 * 100) / 100
    return (
        f"{spec.key.split('/')[-1]} needs {_gb(need)} GB of GPU memory; the GPU worker has a "
        f"{_gb(budget)} GB budget (set GPU_MEMORY_LIMIT_GB or use a larger GPU)"
    )


def _gb(value: float) -> str:
    """10.0, 10.5, 10.46: one decimal when that is exact, else two."""
    text = f"{value:.2f}"
    return text[:-1] if text.endswith("0") else text


def read_states(settings: Settings) -> dict[str, dict[str, object]]:
    """Model states published by the workers; empty when Redis cannot be read in time."""
    try:
        raw = redis_client.get_redis(settings.redis_url).hgetall(STATE_KEY)
    except (RedisError, OSError):
        log.warning("could not read model states from Redis")
        return {}
    out: dict[str, dict[str, object]] = {}
    for k, v in raw.items():
        try:
            out[k.decode() if isinstance(k, bytes) else str(k)] = json.loads(v)
        except ValueError:
            continue
    return out


def _budget_gb(settings: Settings) -> float:
    """The registry's VRAM budget. GPU_MEMORY_LIMIT_GB is also enforced on PyTorch's allocator
    (`torch.cuda.set_per_process_memory_fraction`: a float of the card's total memory), so a model
    that needs more than its declared share fails with out-of-memory instead of crowding others."""
    try:
        import torch
    except ImportError:
        return settings.gpu_memory_limit_gb or 64.0
    if not torch.cuda.is_available():
        return settings.gpu_memory_limit_gb or 64.0
    _free, total = torch.cuda.mem_get_info()
    total_gb = float(total) / 1024**3
    if settings.gpu_memory_limit_gb is not None:
        fraction = min(1.0, max(0.05, settings.gpu_memory_limit_gb / total_gb))
        torch.cuda.set_per_process_memory_fraction(float(fraction))
        return settings.gpu_memory_limit_gb
    return total_gb * 0.9


@lru_cache
def registry() -> ModelRegistry:
    settings = get_settings()
    reg = ModelRegistry(_budget_gb(settings), settings.model_idle_timeout, _publish_state)
    for spec in SPECS:
        reg.register(spec.runner(settings))
    reg.start_idle_reaper()
    return reg
