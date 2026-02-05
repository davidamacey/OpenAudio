"""
CLAP Zero-Shot Audio Classification

LAION CLAP model for zero-shot audio classification and embedding.
"""

import logging

import numpy as np
import torch

from app.core.constants import CLAP_DEFAULT_CATEGORIES

logger = logging.getLogger(__name__)


def get_device() -> torch.device:
    """Get the best available device."""
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return torch.device("mps")
    else:
        return torch.device("cpu")


class CLAPWrapper:
    """
    Wrapper for CLAP audio-text model.

    Provides zero-shot audio classification and embedding extraction.
    """

    def __init__(self):
        """Initialize CLAP wrapper."""
        self.model = None
        self.device = get_device()
        self.sample_rate = 48000  # CLAP uses 48kHz

    def load(self):
        """Load the CLAP model."""
        try:
            import laion_clap

            logger.info("Loading CLAP model")

            self.model = laion_clap.CLAP_Module(enable_fusion=False, device=self.device)
            self.model.load_ckpt()  # Loads default checkpoint

            logger.info(f"CLAP loaded on {self.device}")

        except ImportError:
            logger.error("laion-clap package not installed")
            raise
        except Exception as e:
            logger.error(f"Failed to load CLAP: {e}")
            raise

    def classify(
        self,
        audio: np.ndarray,
        categories: list[str] | None = None,
        sample_rate: int = 48000,
    ) -> list[tuple[str, float]]:
        """
        Zero-shot classification of audio.

        Args:
            audio: Audio array
            categories: List of text categories to classify into
            sample_rate: Audio sample rate

        Returns:
            List of (category, probability) tuples sorted by probability
        """
        if self.model is None:
            self.load()

        if categories is None:
            categories = CLAP_DEFAULT_CATEGORIES

        # Resample if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Normalize
        audio = audio.astype(np.float32)
        if np.max(np.abs(audio)) > 0:
            audio = audio / np.max(np.abs(audio))

        # Get embeddings
        with torch.no_grad():
            audio_embed = self.model.get_audio_embedding_from_data(
                x=[audio],
                use_tensor=False,
            )
            text_embed = self.model.get_text_embedding(
                categories,
                use_tensor=False,
            )

        # Compute similarities
        audio_embed = audio_embed / np.linalg.norm(audio_embed)
        text_embed = text_embed / np.linalg.norm(text_embed, axis=1, keepdims=True)

        similarities = np.dot(audio_embed, text_embed.T).flatten()

        # Softmax to get probabilities
        exp_sim = np.exp(similarities - np.max(similarities))
        probs = exp_sim / np.sum(exp_sim)

        # Sort by probability
        results = list(zip(categories, probs, strict=False))
        results.sort(key=lambda x: x[1], reverse=True)

        return results

    def get_audio_embedding(
        self,
        audio: np.ndarray,
        sample_rate: int = 48000,
    ) -> np.ndarray:
        """
        Extract audio embedding.

        Args:
            audio: Audio array
            sample_rate: Audio sample rate

        Returns:
            512-dimensional embedding vector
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

        # Normalize
        audio = audio.astype(np.float32)
        if np.max(np.abs(audio)) > 0:
            audio = audio / np.max(np.abs(audio))

        # Get embedding
        with torch.no_grad():
            embedding = self.model.get_audio_embedding_from_data(
                x=[audio],
                use_tensor=False,
            )

        return embedding.flatten()

    def get_text_embedding(self, text: str) -> np.ndarray:
        """
        Get text embedding.

        Args:
            text: Text description

        Returns:
            512-dimensional embedding vector
        """
        if self.model is None:
            self.load()

        with torch.no_grad():
            embedding = self.model.get_text_embedding(
                [text],
                use_tensor=False,
            )

        return embedding.flatten()

    def compute_similarity(
        self,
        audio: np.ndarray,
        text: str,
        sample_rate: int = 48000,
    ) -> float:
        """
        Compute similarity between audio and text.

        Args:
            audio: Audio array
            text: Text description
            sample_rate: Audio sample rate

        Returns:
            Cosine similarity score (0-1)
        """
        audio_embed = self.get_audio_embedding(audio, sample_rate)
        text_embed = self.get_text_embedding(text)

        # Normalize
        audio_embed = audio_embed / np.linalg.norm(audio_embed)
        text_embed = text_embed / np.linalg.norm(text_embed)

        # Cosine similarity
        similarity = float(np.dot(audio_embed, text_embed))

        # Scale to 0-1
        similarity = (similarity + 1) / 2

        return similarity

    def detect_custom_events(
        self,
        audio: np.ndarray,
        categories: list[str],
        sample_rate: int = 48000,
        threshold: float = 0.5,
        window_size: float = 2.0,
        hop_size: float = 0.5,
    ) -> list[dict]:
        """
        Detect custom sound events using zero-shot classification.

        Args:
            audio: Audio array
            categories: Custom categories to detect
            sample_rate: Audio sample rate
            threshold: Detection threshold
            window_size: Window size in seconds
            hop_size: Hop size in seconds

        Returns:
            List of detected events
        """
        if self.model is None:
            self.load()

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Resample if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)
            sample_rate = self.sample_rate

        # Process in windows
        window_samples = int(window_size * sample_rate)
        hop_samples = int(hop_size * sample_rate)

        events = []
        current_events: dict[str, dict] = {}

        for start_sample in range(0, len(audio) - window_samples, hop_samples):
            end_sample = start_sample + window_samples
            window = audio[start_sample:end_sample]

            start_time = start_sample / sample_rate
            end_time = end_sample / sample_rate

            # Classify window
            results = self.classify(window, categories, sample_rate)

            detected = set()
            for category, prob in results:
                if prob >= threshold:
                    detected.add(category)

                    if category not in current_events:
                        current_events[category] = {
                            "label": category,
                            "category": "Custom",
                            "start": start_time,
                            "end": end_time,
                            "confidences": [prob],
                        }
                    else:
                        current_events[category]["end"] = end_time
                        current_events[category]["confidences"].append(prob)

            # End events that are no longer detected
            ended = [c for c in current_events if c not in detected]
            for category in ended:
                event = current_events.pop(category)
                events.append(
                    {
                        "label": event["label"],
                        "category": event["category"],
                        "start": event["start"],
                        "end": event["end"],
                        "confidence": float(np.mean(event["confidences"])),
                    }
                )

        # End remaining events
        for _category, event in current_events.items():
            events.append(
                {
                    "label": event["label"],
                    "category": event["category"],
                    "start": event["start"],
                    "end": event["end"],
                    "confidence": float(np.mean(event["confidences"])),
                }
            )

        events.sort(key=lambda x: x["start"])
        logger.info(f"Detected {len(events)} custom events")

        return events

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None

            import gc

            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

            logger.info("Unloaded CLAP model")


def load_clap() -> CLAPWrapper:
    """Load CLAP model."""
    wrapper = CLAPWrapper()
    wrapper.load()
    return wrapper
