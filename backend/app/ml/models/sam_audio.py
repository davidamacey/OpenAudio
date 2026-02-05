"""
SAM Audio Wrapper

Meta's SAM Audio model for text-guided audio source separation.

VRAM Optimization (Lite Mode):
-----------------------------
Standard SAM Audio requires ~11GB VRAM. Lite mode reduces this to ~4-5GB by:
1. Removing vision_encoder (not needed for audio-only separation)
2. Removing visual_ranker, text_ranker (ranking disabled)
3. Removing span_predictor, span_predictor_transform (span prediction disabled)
4. Replacing _get_video_features with a dummy that returns zeros
5. Using bfloat16 precision by default

This allows SAM Audio to run on 6GB GPUs like RTX 3060/4060.
"""

import gc
import logging
import os
import types
from typing import Any

import numpy as np
import torch

from app.core.config import settings

logger = logging.getLogger(__name__)

# Global model cache to avoid reloading (keeps ONE model in memory)
_model_cache: dict[str, Any] = {}
_processor_cache: dict[str, Any] = {}


def get_device() -> torch.device:
    """Get the best available device."""
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    else:
        return torch.device("cpu")


def get_gpu_memory_mb() -> float | None:
    """Get current GPU memory usage in MB."""
    if torch.cuda.is_available():
        return torch.cuda.memory_allocated() / (1024 * 1024)
    return None


def log_gpu_memory(context: str = ""):
    """Log current GPU memory usage."""
    mem = get_gpu_memory_mb()
    if mem is not None:
        logger.debug(f"GPU Memory {context}: {mem:.1f} MB ({mem/1024:.2f} GB)")


def cleanup_gpu_memory():
    """Clean up GPU memory."""
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


class SAMAudioWrapper:
    """
    Wrapper for SAM Audio model with aggressive VRAM optimization.

    Provides text-guided audio source separation using Meta's SAM Audio.
    Lite mode reduces VRAM from ~11GB to ~4-5GB.
    """

    def __init__(
        self,
        model_size: str = "small",
        use_lite: bool = True,
        use_float32: bool = False,
    ):
        """
        Initialize SAM Audio wrapper.

        Args:
            model_size: Model size ('small' or 'base')
            use_lite: Use memory-optimized lite mode (recommended)
            use_float32: Use float32 instead of bfloat16 (higher quality, more VRAM)
        """
        self.model_size = model_size
        self.use_lite = use_lite
        self.use_float32 = use_float32
        self.model = None
        self.processor = None
        self.device = get_device()
        self.sample_rate = 44100
        self.chunk_duration = 25  # seconds (optimal for VRAM/quality balance)
        self._dtype = torch.float32 if use_float32 else torch.bfloat16

    def load(self):
        """Load the SAM Audio model with caching."""
        # Check cache first
        dtype_str = "fp32" if self.use_float32 else "bf16"
        cache_key = f"sam_audio_{self.model_size}_{'lite' if self.use_lite else 'full'}_{self.device}_{dtype_str}"

        if cache_key in _model_cache:
            logger.info(f"Using cached SAM Audio model: {cache_key}")
            self.model = _model_cache[cache_key]
            self.processor = _processor_cache.get(self.model_size)
            return

        try:
            from sam_audio import SAMAudio, SAMAudioProcessor

            model_name = f"facebook/sam-audio-{self.model_size}"
            logger.info(f"Loading SAM Audio model: {model_name} (lite={self.use_lite})")
            log_gpu_memory("before loading")

            # Clear any existing cached models to free VRAM
            if len(_model_cache) > 0:
                logger.info(f"Clearing {len(_model_cache)} cached model(s)...")
                for key in list(_model_cache.keys()):
                    del _model_cache[key]
                for key in list(_processor_cache.keys()):
                    del _processor_cache[key]
                cleanup_gpu_memory()
                log_gpu_memory("after clearing old models")

            # Set environment for model cache
            os.environ["SAM_AUDIO_CACHE"] = settings.MODEL_CACHE_DIR

            # Load model and processor
            hf_token = getattr(settings, "HF_TOKEN", None)
            if hf_token:
                self.model = SAMAudio.from_pretrained(model_name, token=hf_token)
            else:
                self.model = SAMAudio.from_pretrained(model_name)

            self.processor = SAMAudioProcessor.from_pretrained(model_name)

            # Apply lite mode optimizations BEFORE moving to device
            if self.use_lite:
                self._apply_lite_optimizations()

            # Move to device with appropriate dtype
            logger.info(f"Moving model to {self.device} with dtype {self._dtype}")
            self.model = self.model.eval().to(self.device, self._dtype)

            log_gpu_memory("after loading")
            logger.info(f"SAM Audio loaded successfully on {self.device}")

            # Cache the model
            _model_cache[cache_key] = self.model
            _processor_cache[self.model_size] = self.processor

        except ImportError:
            logger.error(
                "sam_audio package not installed. Install with: pip install git+https://github.com/facebookresearch/sam-audio.git"
            )
            raise
        except Exception as e:
            logger.error(f"Failed to load SAM Audio: {e}")
            raise

    def _apply_lite_optimizations(self):
        """
        Apply aggressive memory optimizations for lite mode.

        Reduces VRAM from ~11GB to ~4-5GB by removing unused components.
        """
        if self.model is None:
            return

        logger.info("Applying SAM Audio lite optimizations...")

        try:
            # 1. Get vision encoder dim before deleting (needed for dummy function)
            vision_dim = 1024  # Default
            if hasattr(self.model, "vision_encoder"):
                if hasattr(self.model.vision_encoder, "dim"):
                    vision_dim = self.model.vision_encoder.dim
                elif hasattr(self.model.vision_encoder, "embed_dim"):
                    vision_dim = self.model.vision_encoder.embed_dim
                del self.model.vision_encoder
                gc.collect()
            self.model._vision_encoder_dim = vision_dim
            logger.debug(f"Removed vision_encoder (dim={vision_dim})")

            # 2. Replace _get_video_features with a dummy that returns zeros
            def _get_video_features_lite(self, video, audio_features):
                """Lite replacement: returns zeros instead of visual features."""
                B, T, _ = audio_features.shape
                return audio_features.new_zeros(B, self._vision_encoder_dim, T)

            self.model._get_video_features = types.MethodType(_get_video_features_lite, self.model)
            logger.debug("Replaced _get_video_features with lite version")

            # 3. Remove rankers
            if hasattr(self.model, "visual_ranker") and self.model.visual_ranker is not None:
                del self.model.visual_ranker
                self.model.visual_ranker = None
                gc.collect()
                logger.debug("Removed visual_ranker")

            if hasattr(self.model, "text_ranker") and self.model.text_ranker is not None:
                del self.model.text_ranker
                self.model.text_ranker = None
                gc.collect()
                logger.debug("Removed text_ranker")

            # 4. Remove span predictor components
            if hasattr(self.model, "span_predictor") and self.model.span_predictor is not None:
                del self.model.span_predictor
                self.model.span_predictor = None
                gc.collect()
                logger.debug("Removed span_predictor")

            if (
                hasattr(self.model, "span_predictor_transform")
                and self.model.span_predictor_transform is not None
            ):
                del self.model.span_predictor_transform
                self.model.span_predictor_transform = None
                gc.collect()
                logger.debug("Removed span_predictor_transform")

            # Final cleanup
            cleanup_gpu_memory()
            log_gpu_memory("after lite optimizations")
            logger.info("SAM Audio lite optimizations applied successfully")

        except Exception as e:
            logger.warning(f"Could not apply all lite optimizations: {e}")

    def separate(
        self,
        audio: np.ndarray,
        text_prompt: str,
        sample_rate: int = 44100,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Separate audio based on text description.

        Args:
            audio: Input audio array
            text_prompt: Description of sound to extract
            sample_rate: Audio sample rate

        Returns:
            Tuple of (extracted_audio, residual_audio)
        """
        if self.model is None:
            self.load()

        # Resample if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Process in chunks for long audio
        chunk_samples = int(self.chunk_duration * self.sample_rate)

        if len(audio) <= chunk_samples:
            return self._separate_chunk(audio, text_prompt)

        # Process chunks with memory cleanup between each
        extracted_chunks = []
        residual_chunks = []
        total_chunks = (len(audio) + chunk_samples - 1) // chunk_samples

        logger.info(f"Processing {total_chunks} chunks ({self.chunk_duration}s each)")
        log_gpu_memory("before chunked separation")

        for chunk_idx, i in enumerate(range(0, len(audio), chunk_samples)):
            chunk = audio[i : i + chunk_samples]

            # Skip very short final chunks (less than 1 second)
            if len(chunk) < self.sample_rate:
                logger.debug(f"Skipping chunk {chunk_idx + 1} (too short)")
                break

            logger.debug(f"Processing chunk {chunk_idx + 1}/{total_chunks}")
            extracted, residual = self._separate_chunk(chunk, text_prompt)
            extracted_chunks.append(extracted)
            residual_chunks.append(residual)

        # Concatenate chunks
        extracted = np.concatenate(extracted_chunks)
        residual = np.concatenate(residual_chunks)

        return extracted, residual

    def _separate_chunk(
        self,
        audio: np.ndarray,
        text_prompt: str,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Separate a single audio chunk.

        Uses torch.inference_mode() and autocast for optimal performance.
        """
        # Convert to tensor with appropriate dtype
        audio_tensor = torch.from_numpy(audio).to(self.device, self._dtype)
        if audio_tensor.ndim == 1:
            audio_tensor = audio_tensor.unsqueeze(0).unsqueeze(0)

        # Use inference_mode (more efficient than no_grad) + autocast for mixed precision
        with torch.inference_mode(), torch.cuda.amp.autocast(enabled=(self.device.type == "cuda")):
            # Run separation with optimized settings
            output = self.model.separate(
                audio_tensor,
                text_prompt,
                sample_rate=self.sample_rate,
                predict_spans=False,  # Disable span prediction (saves compute)
                reranking_candidates=1,  # Minimal reranking (saves compute)
            )

        # Extract results and move to CPU
        extracted = output["extracted"].float().cpu().numpy().squeeze()
        residual = output["residual"].float().cpu().numpy().squeeze()

        # Clean up GPU memory after each chunk
        del audio_tensor, output
        if self.device.type == "cuda":
            torch.cuda.empty_cache()

        return extracted, residual

    def unload(self):
        """Unload the model to free memory."""
        if self.model is not None:
            del self.model
            self.model = None

            import gc

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

            logger.info("Unloaded SAM Audio model")


def load_sam_audio(model_size: str = "small", use_lite: bool = True) -> SAMAudioWrapper:
    """
    Load SAM Audio model.

    Args:
        model_size: Model size
        use_lite: Use lite mode

    Returns:
        SAMAudioWrapper instance
    """
    wrapper = SAMAudioWrapper(model_size=model_size, use_lite=use_lite)
    wrapper.load()
    return wrapper
