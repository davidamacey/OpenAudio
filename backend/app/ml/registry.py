"""
Model Registry

VRAM-aware model loading and unloading.
"""

import gc
import logging
import threading
from collections.abc import Callable
from typing import Any

try:
    import torch

    HAS_TORCH = True
except ImportError:
    torch = None  # type: ignore[assignment]
    HAS_TORCH = False

from app.core.config import settings

logger = logging.getLogger(__name__)


class ModelInfo:
    """Information about a registered model."""

    def __init__(
        self,
        name: str,
        loader: Callable,
        vram_mb: int = 0,
        priority: int = 0,
    ):
        """
        Initialize model info.

        Args:
            name: Model name
            loader: Function to load the model
            vram_mb: Estimated VRAM usage in MB
            priority: Priority (higher = keep loaded longer)
        """
        self.name = name
        self.loader = loader
        self.vram_mb = vram_mb
        self.priority = priority
        self.instance: Any | None = None
        self.last_used: float = 0
        self.use_count: int = 0


class ModelRegistry:
    """
    Registry for ML models with VRAM management.

    Handles loading/unloading models based on available GPU memory.
    """

    def __init__(self, max_vram_mb: int | None = None):
        """
        Initialize model registry.

        Args:
            max_vram_mb: Maximum VRAM to use (None = auto-detect)
        """
        self._models: dict[str, ModelInfo] = {}
        self._lock = threading.Lock()
        self._max_vram = max_vram_mb
        self._device = self._get_device()

    def _get_device(self) -> Any:
        """Get the best available device."""
        if not HAS_TORCH:
            return "cpu"
        if torch.cuda.is_available():
            return torch.device("cuda")
        elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return torch.device("mps")
        else:
            return torch.device("cpu")

    def _get_available_vram(self) -> int:
        """Get available VRAM in MB."""
        if not HAS_TORCH:
            return float("inf")
        if self._device.type != "cuda":
            return float("inf")

        try:
            free_memory = torch.cuda.mem_get_info()[0]
            return free_memory // (1024 * 1024)
        except Exception:
            return 8000  # Default assumption

    def _get_max_vram(self) -> int:
        """Get maximum VRAM to use."""
        if self._max_vram:
            return self._max_vram

        if not HAS_TORCH:
            return float("inf")
        if self._device.type != "cuda":
            return float("inf")

        try:
            total = torch.cuda.get_device_properties(0).total_memory
            return int(total * settings.GPU_MEMORY_FRACTION // (1024 * 1024))
        except Exception:
            return 8000

    def register(
        self,
        name: str,
        loader: Callable,
        vram_mb: int = 0,
        priority: int = 0,
    ):
        """
        Register a model.

        Args:
            name: Model name
            loader: Function to load the model
            vram_mb: Estimated VRAM usage
            priority: Loading priority
        """
        with self._lock:
            self._models[name] = ModelInfo(
                name=name,
                loader=loader,
                vram_mb=vram_mb,
                priority=priority,
            )
            logger.info(f"Registered model: {name} (VRAM: {vram_mb}MB)")

    def get(self, name: str) -> Any:
        """
        Get a model, loading it if necessary.

        Args:
            name: Model name

        Returns:
            Model instance

        Raises:
            KeyError: If model not registered
        """
        import time

        with self._lock:
            if name not in self._models:
                raise KeyError(f"Model '{name}' not registered")

            info = self._models[name]

            # Return if already loaded
            if info.instance is not None:
                info.last_used = time.time()
                info.use_count += 1
                return info.instance

            # Check VRAM and unload if needed
            available = self._get_available_vram()
            if info.vram_mb > available:
                self._free_vram(info.vram_mb - available + 500)  # Extra buffer

            # Load model
            logger.info(f"Loading model: {name}")
            try:
                info.instance = info.loader()
                info.last_used = time.time()
                info.use_count = 1
                logger.info(f"Loaded model: {name}")
                return info.instance
            except Exception as e:
                logger.error(f"Failed to load model {name}: {e}")
                raise

    def _free_vram(self, needed_mb: int):
        """
        Free VRAM by unloading models.

        Args:
            needed_mb: Amount of VRAM needed in MB
        """

        # Sort loaded models by priority and last use
        loaded = [(name, info) for name, info in self._models.items() if info.instance is not None]
        loaded.sort(key=lambda x: (x[1].priority, x[1].last_used))

        freed = 0
        for name, info in loaded:
            if freed >= needed_mb:
                break

            logger.info(f"Unloading model: {name} to free {info.vram_mb}MB")
            self._unload(name)
            freed += info.vram_mb

    def _unload(self, name: str):
        """
        Unload a model.

        Args:
            name: Model name
        """
        if name not in self._models:
            return

        info = self._models[name]
        if info.instance is not None:
            del info.instance
            info.instance = None
            gc.collect()
            if HAS_TORCH and torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info(f"Unloaded model: {name}")

    def unload(self, name: str):
        """
        Unload a specific model.

        Args:
            name: Model name
        """
        with self._lock:
            self._unload(name)

    def unload_all(self):
        """Unload all models."""
        with self._lock:
            for name in list(self._models.keys()):
                self._unload(name)

    def is_loaded(self, name: str) -> bool:
        """Check if a model is loaded."""
        with self._lock:
            if name not in self._models:
                return False
            return self._models[name].instance is not None

    def get_stats(self) -> dict[str, Any]:
        """Get registry statistics."""
        with self._lock:
            loaded = [n for n, i in self._models.items() if i.instance is not None]
            total_vram = sum(i.vram_mb for i in self._models.values() if i.instance is not None)

            return {
                "registered": len(self._models),
                "loaded": len(loaded),
                "loaded_models": loaded,
                "total_vram_used_mb": total_vram,
                "available_vram_mb": self._get_available_vram(),
                "max_vram_mb": self._get_max_vram(),
                "device": str(self._device),
            }


# Global model registry
model_registry = ModelRegistry()


# Register models
def _load_pyannote():
    """Load PyAnnote diarization pipeline."""
    from app.ml.pyannote_v4 import load_diarization_pipeline

    return load_diarization_pipeline()


def _load_wespeaker():
    """Load WeSpeaker embedding model."""
    from app.ml.pyannote_v4 import load_embedding_model

    return load_embedding_model()


def _load_yamnet():
    """Load YAMNet model."""
    from app.ml.models.yamnet import load_yamnet

    return load_yamnet()


def _load_demucs():
    """Load Demucs model."""
    from app.ml.models.demucs import load_demucs

    return load_demucs()


def _load_clap():
    """Load CLAP model."""
    from app.ml.models.clap import load_clap

    return load_clap()


def _load_deepfilter():
    """Load DeepFilterNet model."""
    from app.ml.models.deepfilter import load_deepfilter

    return load_deepfilter()


def _load_sam_audio_small():
    """Load SAM Audio small model (lite mode)."""
    from app.ml.models.sam_audio import SAMAudioWrapper

    wrapper = SAMAudioWrapper(model_size="small", use_lite=True)
    wrapper.load()
    return wrapper


def _load_sam_audio_base():
    """Load SAM Audio base model (lite mode)."""
    from app.ml.models.sam_audio import SAMAudioWrapper

    wrapper = SAMAudioWrapper(model_size="base", use_lite=True)
    wrapper.load()
    return wrapper


def _load_beats():
    """Load BEATs model."""
    from app.ml.models.beats import load_beats

    return load_beats()


def _load_ast():
    """Load AST model."""
    from app.ml.models.ast_model import load_ast

    return load_ast()


def _load_emotion2vec():
    """Load Emotion2Vec+ model."""
    from app.ml.models.emotion2vec import load_emotion2vec

    return load_emotion2vec()


def _load_silero_vad():
    """Load Silero VAD model."""
    from app.ml.models.silero_vad import load_silero_vad

    return load_silero_vad()


# Register all models with estimated VRAM usage (only when PyTorch available)
# VRAM estimates are for lite/optimized modes where applicable
if HAS_TORCH:
    model_registry.register("pyannote", _load_pyannote, vram_mb=2000, priority=10)
    model_registry.register("wespeaker", _load_wespeaker, vram_mb=500, priority=9)
    model_registry.register("yamnet", _load_yamnet, vram_mb=100, priority=5)
    model_registry.register("demucs", _load_demucs, vram_mb=4000, priority=3)
    model_registry.register("clap", _load_clap, vram_mb=1500, priority=4)
    model_registry.register("deepfilter", _load_deepfilter, vram_mb=500, priority=6)

    # SAM Audio with lite mode optimization (11GB -> 4-5GB VRAM)
    model_registry.register("sam_audio_small", _load_sam_audio_small, vram_mb=3500, priority=2)
    model_registry.register("sam_audio_base", _load_sam_audio_base, vram_mb=5000, priority=1)

    # New models
    model_registry.register("beats", _load_beats, vram_mb=400, priority=5)
    model_registry.register("ast", _load_ast, vram_mb=1000, priority=5)
    model_registry.register("emotion2vec", _load_emotion2vec, vram_mb=1000, priority=4)

# Silero VAD: ONNX-based, CPU-only, no torch needed
model_registry.register("silero_vad", _load_silero_vad, vram_mb=0, priority=7)
