"""Model runtime seam (plan 3.3): one interface per task returning plain dataclasses, and a registry
that owns loading with a VRAM budget and idle unload.

Workers call only these interfaces. Nothing outside `app/ml/runners/` imports a model library, so a
later serving engine replaces the runners without touching the workers.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from app.db.enums import ModelTask

log = logging.getLogger(__name__)


# ---- results -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Span:
    start_s: float
    end_s: float


@dataclass(frozen=True)
class SpeechRegion(Span):
    confidence: float | None = None


@dataclass(frozen=True)
class Turn(Span):
    speaker: str


@dataclass(frozen=True)
class Diarization:
    turns: list[Turn]
    overlaps: list[Span]
    # Speaker label -> 256-dim embedding (WeSpeaker ResNet34 via pyannote 4). Every label with
    # turns has one; a missing embedding is an error, never silently skipped (BE C5).
    embeddings: dict[str, list[float]]


@dataclass(frozen=True)
class EventTag(Span):
    label: str
    confidence: float


@dataclass(frozen=True)
class Emotion:
    label: str
    confidence: float
    scores: dict[str, float]


@dataclass(frozen=True)
class Word(Span):
    word: str
    confidence: float | None = None


@dataclass(frozen=True)
class Segment(Span):
    text: str
    words: list[Word] = field(default_factory=list)
    language: str | None = None  # set when one transcript mixes languages


@dataclass(frozen=True)
class Transcript:
    language: str | None
    segments: list[Segment]
    model_key: str


@dataclass(frozen=True)
class AudioInput:
    """Mono float32 audio at the runner's rate, the canonical file it came from, and a language
    hint (None: detect). Local runners read `audio`; a remote service uploads `path` and calls
    `check` while it waits, which raises to stop the job (a cancel)."""

    audio: np.ndarray
    path: Path
    language: str | None
    check: Callable[[], None] = lambda: None


@dataclass(frozen=True)
class Separation:
    target: np.ndarray  # (frames,) float32
    residual: np.ndarray
    sample_rate: int


@dataclass(frozen=True)
class LanguageGuess(Span):
    """The spoken language of a stretch of audio: an ISO 639-1 code, its probability and the top
    scores. A runner returns the span of the audio it was given (0 to its length)."""

    language: str
    confidence: float
    scores: dict[str, float]


@dataclass(frozen=True)
class QualityScores:
    """Speech MOS (1..5) and the four Audiobox Aesthetics axes (about 1..10); a scorer fills the
    fields it measures and leaves the others None."""

    speech_mos: float | None = None
    pq: float | None = None
    pc: float | None = None
    ce: float | None = None
    cu: float | None = None


@dataclass(frozen=True)
class SpoofScore:
    score: float  # 0 = bona fide speech, 1 = synthetic or spoofed


# ---- runners -------------------------------------------------------------------------------------


class ModelRunner(Protocol):
    key: str
    task: ModelTask
    licence: str
    vram_gb: float

    @property
    def revision(self) -> str: ...

    def load(self) -> None: ...

    def unload(self) -> None: ...


@runtime_checkable
class VoiceActivity(ModelRunner, Protocol):
    sample_rate: int

    def speech(self, audio: np.ndarray, threshold: float) -> list[SpeechRegion]: ...


@runtime_checkable
class Diarizer(ModelRunner, Protocol):
    sample_rate: int

    def diarize(
        self,
        audio: np.ndarray,
        *,
        num_speakers: int | None,
        min_speakers: int | None,
        max_speakers: int | None,
    ) -> Diarization: ...


@runtime_checkable
class EventTagger(ModelRunner, Protocol):
    sample_rate: int
    window_s: float

    def tag_window(self, audio: np.ndarray) -> dict[str, float]:
        """Class probabilities for one window of at most `window_s` seconds."""
        ...


@runtime_checkable
class EmotionClassifier(ModelRunner, Protocol):
    sample_rate: int
    min_seconds: float

    def classify(self, audio: np.ndarray) -> Emotion: ...


@runtime_checkable
class Transcriber(ModelRunner, Protocol):
    sample_rate: int

    def transcribe(self, item: AudioInput) -> Transcript: ...


@runtime_checkable
class Enhancer(ModelRunner, Protocol):
    def enhance_file(
        self, src: Path, dest: Path, *, strength: float, progress: Callable[[float], None]
    ) -> None: ...


@runtime_checkable
class Separator(ModelRunner, Protocol):
    sample_rate: int
    chunk_s: float

    def separate(self, audio: np.ndarray, prompt: str) -> Separation:
        """Separate one chunk (mono float32 at `sample_rate`, at most `chunk_s` long)."""
        ...


@runtime_checkable
class LanguageIdentifier(ModelRunner, Protocol):
    sample_rate: int
    min_seconds: float

    def identify(self, audio: np.ndarray) -> LanguageGuess: ...


@runtime_checkable
class AudioEmbedder(ModelRunner, Protocol):
    """Audio and text in one space: both return L2-normalised float32 rows of `dim`."""

    sample_rate: int
    window_s: float
    dim: int

    def embed_audio(self, windows: list[np.ndarray]) -> np.ndarray: ...

    def embed_text(self, texts: list[str]) -> np.ndarray: ...


@runtime_checkable
class QualityScorer(ModelRunner, Protocol):
    sample_rate: int

    def score(self, audio: np.ndarray, *, speech: bool) -> QualityScores: ...


@runtime_checkable
class SpoofDetector(ModelRunner, Protocol):
    sample_rate: int
    window_s: float

    def score(self, audio: np.ndarray) -> SpoofScore: ...


@runtime_checkable
class AudioLanguageModel(ModelRunner, Protocol):
    """Answers a prompt about audio. A text-only engine (max_audio_s == 0) is given no audio and
    reasons over `context` alone."""

    sample_rate: int
    max_audio_s: float

    def generate(self, audio: np.ndarray | None, prompt: str, context: str) -> str: ...


# ---- registry ------------------------------------------------------------------------------------


@dataclass
class _Slot:
    runner: ModelRunner
    loaded: bool = False
    in_use: int = 0
    last_used: float = 0.0


class ModelRegistry:
    """Loads runners on first use, unloads the least recently used idle ones to stay under the VRAM
    budget, and unloads anything idle longer than `idle_timeout_s`. One registry per process."""

    def __init__(
        self,
        budget_gb: float,
        idle_timeout_s: float,
        on_state: Callable[[str, str, bool], None] | None = None,
    ) -> None:
        self.budget_gb = budget_gb
        self.idle_timeout_s = idle_timeout_s
        self._slots: dict[str, _Slot] = {}
        self._lock = threading.RLock()
        self._on_state = on_state or (lambda _k, _s, _b: None)
        self._reaper: threading.Thread | None = None

    def register(self, runner: ModelRunner) -> None:
        with self._lock:
            self._slots.setdefault(runner.key, _Slot(runner))

    def used_gb(self) -> float:
        return sum(s.runner.vram_gb for s in self._slots.values() if s.loaded)

    def _make_room(self, need_gb: float) -> None:
        idle = sorted(
            (s for s in self._slots.values() if s.loaded and s.in_use == 0),
            key=lambda s: s.last_used,
        )
        while self.used_gb() + need_gb > self.budget_gb and idle:
            self._unload(idle.pop(0))
        if self.used_gb() + need_gb > self.budget_gb:
            raise MemoryError(
                f"{need_gb:.1f} GB needed but only {self.budget_gb - self.used_gb():.1f} GB of the "
                f"{self.budget_gb:.1f} GB budget is free"
            )

    def _unload(self, slot: _Slot) -> None:
        slot.runner.unload()
        slot.loaded = False
        self._on_state(slot.runner.key, "idle", False)
        log.info("unloaded %s", slot.runner.key)

    @contextmanager
    def use(self, key: str) -> Iterator[ModelRunner]:
        with self._lock:
            slot = self._slots[key]
            if not slot.loaded:
                self._make_room(slot.runner.vram_gb)
                self._on_state(key, "loading", True)
                try:
                    slot.runner.load()
                except BaseException:
                    self._on_state(key, "failed", False)
                    raise
                slot.loaded = True
            slot.in_use += 1
            self._on_state(key, "loaded", True)
        try:
            yield slot.runner
        finally:
            with self._lock:
                slot.in_use -= 1
                slot.last_used = time.monotonic()
                self._on_state(key, "loaded", slot.in_use > 0)

    def unload_all(self) -> None:
        """Give back the memory of every model no job is using."""
        with self._lock:
            for slot in self._slots.values():
                if slot.loaded and slot.in_use == 0:
                    self._unload(slot)

    def unload_idle(self, now: float | None = None) -> list[str]:
        moment = time.monotonic() if now is None else now
        unloaded = []
        with self._lock:
            for slot in self._slots.values():
                if (
                    slot.loaded
                    and slot.in_use == 0
                    and moment - slot.last_used > self.idle_timeout_s
                ):
                    self._unload(slot)
                    unloaded.append(slot.runner.key)
        return unloaded

    def start_idle_reaper(self, every_s: float = 30.0) -> None:
        if self._reaper is not None:
            return

        def loop() -> None:
            while True:
                time.sleep(every_s)
                try:
                    self.unload_idle()
                except Exception:
                    log.exception("idle unload failed")

        self._reaper = threading.Thread(target=loop, name="model-idle-unload", daemon=True)
        self._reaper.start()
