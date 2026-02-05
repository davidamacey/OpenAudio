"""
Demucs Stem Separation

Demucs model for music source separation.
"""

import logging
import os

import numpy as np
import torch

from app.core.config import settings
from app.core.constants import DEMUCS_STEMS

logger = logging.getLogger(__name__)


def get_device() -> torch.device:
    """Get the best available device."""
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    else:
        return torch.device("cpu")


class DemucsWrapper:
    """
    Wrapper for Demucs source separation model.
    """

    def __init__(self, model_name: str = "htdemucs"):
        """
        Initialize Demucs wrapper.

        Args:
            model_name: Demucs model variant
        """
        self.model_name = model_name
        self.model = None
        self.device = get_device()
        self.sample_rate = 44100

    def load(self):
        """Load the Demucs model."""
        try:
            from demucs import pretrained

            logger.info(f"Loading Demucs model: {self.model_name}")

            self.model = pretrained.get_model(self.model_name)
            self.model = self.model.to(self.device)
            self.model.eval()

            logger.info(f"Demucs loaded on {self.device}")

        except ImportError:
            logger.error("demucs package not installed")
            raise
        except Exception as e:
            logger.error(f"Failed to load Demucs: {e}")
            raise

    def separate(
        self,
        audio: np.ndarray,
        sample_rate: int = 44100,
        stems: list[str] | None = None,
    ) -> dict[str, np.ndarray]:
        """
        Separate audio into stems.

        Args:
            audio: Input audio array (channels, samples) or (samples,)
            sample_rate: Audio sample rate
            stems: Which stems to return (default: all)

        Returns:
            Dictionary mapping stem name to audio array
        """
        from demucs.apply import apply_model

        if self.model is None:
            self.load()

        # Default to all stems
        if stems is None:
            stems = list(DEMUCS_STEMS)

        # Ensure stereo
        if len(audio.shape) == 1:
            audio = np.stack([audio, audio])
        elif audio.shape[0] > 2:
            audio = audio[:2]

        # Resample if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(audio.shape[1] * self.sample_rate / sample_rate)
            audio = np.array(
                [
                    signal.resample(audio[0], num_samples),
                    signal.resample(audio[1], num_samples),
                ]
            )

        # Convert to tensor
        audio_tensor = torch.from_numpy(audio).float().to(self.device)
        audio_tensor = audio_tensor.unsqueeze(0)  # Add batch dimension

        # Run separation
        with torch.no_grad():
            sources = apply_model(
                self.model,
                audio_tensor,
                shifts=settings.DEMUCS_SHIFTS,
                overlap=settings.DEMUCS_OVERLAP,
                device=self.device,
            )

        # Extract requested stems
        source_names = self.model.sources
        results = {}

        for stem in stems:
            if stem in source_names:
                idx = source_names.index(stem)
                stem_audio = sources[0, idx].cpu().numpy()
                results[stem] = stem_audio

        logger.info(f"Separated into {len(results)} stems: {list(results.keys())}")
        return results

    def separate_file(
        self,
        input_path: str,
        output_dir: str,
        stems: list[str] | None = None,
    ) -> dict[str, str]:
        """
        Separate an audio file and save stems.

        Args:
            input_path: Input audio file path
            output_dir: Output directory for stems
            stems: Which stems to extract

        Returns:
            Dictionary mapping stem name to output file path
        """
        import soundfile as sf

        # Load audio
        audio, sr = sf.read(input_path)
        audio = audio.T  # Convert to (channels, samples)

        # Separate
        separated = self.separate(audio, sr, stems)

        # Save stems
        os.makedirs(output_dir, exist_ok=True)
        output_paths = {}

        for stem_name, stem_audio in separated.items():
            output_path = os.path.join(output_dir, f"{stem_name}.wav")
            sf.write(output_path, stem_audio.T, self.sample_rate)
            output_paths[stem_name] = output_path

        logger.info(f"Saved {len(output_paths)} stems to {output_dir}")
        return output_paths

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None

            import gc

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

            logger.info("Unloaded Demucs model")


def load_demucs(model_name: str = "htdemucs") -> DemucsWrapper:
    """
    Load Demucs model.

    Args:
        model_name: Model variant

    Returns:
        DemucsWrapper instance
    """
    wrapper = DemucsWrapper(model_name=model_name)
    wrapper.load()
    return wrapper
