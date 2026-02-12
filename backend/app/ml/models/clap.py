"""
CLAP Zero-Shot Audio Classification

HuggingFace Transformers CLAP model for zero-shot audio classification and embedding.
Uses laion/larger_clap_music_and_speech (numpy 2.x compatible).
"""

import logging

import numpy as np
import torch

from app.core.constants import CLAP_DEFAULT_CATEGORIES
from app.ml.utils import get_device

logger = logging.getLogger(__name__)

CLAP_MODEL_ID = "laion/larger_clap_music_and_speech"


def _extract_features(raw_output):
    """Extract tensor from model output, handling both raw tensor and BaseModelOutputWithPooling."""
    if hasattr(raw_output, 'pooler_output'):
        return raw_output.pooler_output
    if hasattr(raw_output, 'last_hidden_state'):
        return raw_output.last_hidden_state[:, 0, :]
    return raw_output


class CLAPWrapper:
    """
    Wrapper for CLAP audio-text model using HuggingFace Transformers.

    Provides zero-shot audio classification and embedding extraction.
    """

    def __init__(self):
        """Initialize CLAP wrapper."""
        self.model = None
        self.processor = None
        self.device = get_device()
        self.sample_rate = 48000  # CLAP uses 48kHz

    def load(self):
        """Load the CLAP model."""
        try:
            from transformers import ClapModel, ClapProcessor

            logger.info(f"Loading CLAP model: {CLAP_MODEL_ID}")

            self.processor = ClapProcessor.from_pretrained(CLAP_MODEL_ID)
            self.model = ClapModel.from_pretrained(CLAP_MODEL_ID).to(self.device)
            self.model.eval()

            logger.info(f"CLAP loaded on {self.device}")

        except Exception as e:
            logger.error(f"Failed to load CLAP: {e}")
            raise

    def _ensure_loaded(self):
        if self.model is None:
            self.load()

    def _prepare_audio(self, audio: np.ndarray, sample_rate: int) -> np.ndarray:
        """Prepare audio for CLAP: mono, float32, resampled."""
        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        # Resample if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)

        # Normalize
        peak = np.max(np.abs(audio))
        if peak > 0:
            audio = audio / peak

        return audio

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
        self._ensure_loaded()

        if categories is None:
            categories = CLAP_DEFAULT_CATEGORIES

        audio = self._prepare_audio(audio, sample_rate)

        # Get embeddings
        with torch.no_grad():
            audio_inputs = self.processor(
                audio=[audio],
                return_tensors="pt",
                sampling_rate=self.sample_rate,
            ).to(self.device)
            raw_audio = self.model.get_audio_features(**audio_inputs)
            audio_embed = _extract_features(raw_audio)
            audio_embed = audio_embed.cpu().numpy()

            text_inputs = self.processor(
                text=categories,
                return_tensors="pt",
                padding=True,
            ).to(self.device)
            raw_text = self.model.get_text_features(**text_inputs)
            text_embed = _extract_features(raw_text)
            text_embed = text_embed.cpu().numpy()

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
        self._ensure_loaded()

        audio = self._prepare_audio(audio, sample_rate)

        with torch.no_grad():
            inputs = self.processor(
                audio=[audio],
                return_tensors="pt",
                sampling_rate=self.sample_rate,
            ).to(self.device)
            raw = self.model.get_audio_features(**inputs)
            embedding = _extract_features(raw)

        return embedding.cpu().numpy().flatten()

    def get_text_embedding(self, text: str) -> np.ndarray:
        """
        Get text embedding.

        Args:
            text: Text description

        Returns:
            512-dimensional embedding vector
        """
        self._ensure_loaded()

        with torch.no_grad():
            inputs = self.processor(
                text=[text],
                return_tensors="pt",
                padding=True,
            ).to(self.device)
            raw = self.model.get_text_features(**inputs)
            embedding = _extract_features(raw)

        return embedding.cpu().numpy().flatten()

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
        min_duration: float = 0.0,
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
            min_duration: Minimum event duration in seconds

        Returns:
            List of detected events
        """
        self._ensure_loaded()

        audio = self._prepare_audio(audio, sample_rate)
        effective_sr = self.sample_rate

        # Process in windows
        window_samples = int(window_size * effective_sr)
        hop_samples = int(hop_size * effective_sr)

        events = []
        current_events: dict[str, dict] = {}

        for start_sample in range(0, len(audio) - window_samples, hop_samples):
            end_sample = start_sample + window_samples
            window = audio[start_sample:end_sample]

            start_time = start_sample / effective_sr
            end_time = end_sample / effective_sr

            # Classify window
            results = self.classify(window, categories, effective_sr)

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

        # Filter by minimum duration
        if min_duration > 0:
            events = [e for e in events if e["end"] - e["start"] >= min_duration]

        events.sort(key=lambda x: x["start"])
        logger.info(f"Detected {len(events)} custom events")

        return events

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            del self.processor
            self.model = None
            self.processor = None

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
