"""
DeepFilterNet Audio Enhancement

DeepFilterNet for real-time speech enhancement and noise reduction.
"""

import logging

import numpy as np

from app.core.config import settings

logger = logging.getLogger(__name__)


class DeepFilterWrapper:
    """
    Wrapper for DeepFilterNet noise reduction.
    """

    def __init__(self):
        """Initialize DeepFilterNet wrapper."""
        self.model = None
        self.df_state = None
        self.sample_rate = 48000  # DeepFilterNet native sample rate

    def load(self):
        """Load the DeepFilterNet model."""
        try:
            from df import init_df

            logger.info("Loading DeepFilterNet model")

            self.model, self.df_state, _ = init_df()

            logger.info("DeepFilterNet loaded")

        except ImportError:
            logger.error("deepfilternet package not installed")
            raise
        except Exception as e:
            logger.error(f"Failed to load DeepFilterNet: {e}")
            raise

    def enhance(
        self,
        audio: np.ndarray,
        sample_rate: int = 48000,
        atten_limit: float | None = None,
    ) -> np.ndarray:
        """
        Enhance audio by reducing noise.

        Args:
            audio: Input audio array
            sample_rate: Audio sample rate
            atten_limit: Attenuation limit in dB (default from settings)

        Returns:
            Enhanced audio array
        """
        from df import enhance

        if self.model is None:
            self.load()

        if atten_limit is None:
            atten_limit = settings.DEEPFILTER_ATTEN_LIMIT

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Resample if needed
        original_sr = sample_rate
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)
            sample_rate = self.sample_rate

        # Ensure float32
        audio = audio.astype(np.float32)

        # Normalize
        max_val = np.max(np.abs(audio))
        if max_val > 0:
            audio = audio / max_val

        # Enhance
        enhanced = enhance(
            self.model,
            self.df_state,
            audio,
            atten_lim_db=atten_limit,
        )

        # Restore original scale
        enhanced = enhanced * max_val

        # Resample back if needed
        if original_sr != self.sample_rate:
            from scipy import signal

            num_samples = int(len(enhanced) * original_sr / self.sample_rate)
            enhanced = signal.resample(enhanced, num_samples)

        logger.info(f"Enhanced audio with atten_limit={atten_limit}dB")
        return enhanced

    def enhance_file(
        self,
        input_path: str,
        output_path: str,
        atten_limit: float | None = None,
    ) -> str:
        """
        Enhance an audio file.

        Args:
            input_path: Input audio file path
            output_path: Output audio file path
            atten_limit: Attenuation limit in dB

        Returns:
            Output file path
        """
        import soundfile as sf

        # Load audio
        audio, sr = sf.read(input_path)

        # Enhance
        enhanced = self.enhance(audio, sr, atten_limit)

        # Save
        sf.write(output_path, enhanced, sr)

        logger.info(f"Enhanced {input_path} -> {output_path}")
        return output_path

    def estimate_noise_level(
        self,
        audio: np.ndarray,
        sample_rate: int = 48000,
    ) -> float:
        """
        Estimate noise level in audio.

        Args:
            audio: Input audio array
            sample_rate: Audio sample rate

        Returns:
            Estimated noise level in dB
        """
        # Simple noise estimation using RMS of quiet segments
        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Calculate RMS in windows
        window_size = int(0.02 * sample_rate)  # 20ms windows
        hop_size = window_size // 2

        rms_values = []
        for i in range(0, len(audio) - window_size, hop_size):
            window = audio[i : i + window_size]
            rms = np.sqrt(np.mean(window**2))
            rms_values.append(rms)

        rms_values = np.array(rms_values)

        # Noise floor is estimated from the quietest 10% of windows
        sorted_rms = np.sort(rms_values)
        noise_floor = (
            np.mean(sorted_rms[: max(1, len(sorted_rms) // 10)]) if len(sorted_rms) > 0 else 0
        )

        # Convert to dB
        noise_db = 20 * np.log10(noise_floor) if noise_floor > 0 else -100

        return float(noise_db)

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None
            self.df_state = None

            import gc

            gc.collect()

            logger.info("Unloaded DeepFilterNet model")


def load_deepfilter() -> DeepFilterWrapper:
    """Load DeepFilterNet model."""
    wrapper = DeepFilterWrapper()
    wrapper.load()
    return wrapper
