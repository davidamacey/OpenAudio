"""
Emotion2Vec+ Emotion Detection

Emotion2Vec+ Large model for speech emotion recognition via FunASR.
Detects 8 emotions: angry, disgusted, fearful, happy, neutral, other, sad, surprised.
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)

EMOTION_LABELS = [
    "angry",
    "disgusted",
    "fearful",
    "happy",
    "neutral",
    "other",
    "sad",
    "surprised",
]


class Emotion2VecWrapper:
    """Wrapper for Emotion2Vec+ emotion detection."""

    def __init__(self, model_name: str = "iic/emotion2vec_plus_large"):
        """Initialize Emotion2Vec+ wrapper.

        Args:
            model_name: FunASR model name
        """
        self.model = None
        self.model_name = model_name
        self.sample_rate = 16000

    def load(self):
        """Load the Emotion2Vec+ model."""
        logger.info(f"Loading Emotion2Vec+ model: {self.model_name}")

        try:
            from funasr import AutoModel

            self.model = AutoModel(model=self.model_name)
            logger.info("Emotion2Vec+ model loaded")

        except Exception as e:
            logger.error(f"Failed to load Emotion2Vec+: {e}")
            raise

    def predict_emotion(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
    ) -> dict:
        """Predict emotion for a single audio segment.

        Args:
            audio: Audio array (mono, float32)
            sample_rate: Audio sample rate

        Returns:
            Dict with emotion, confidence, and full scores distribution
        """
        if self.model is None:
            self.load()

        # Resample to 16kHz if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        # Run inference
        result = self.model.generate(audio, granularity="utterance", extract_embedding=False)

        if not result or len(result) == 0:
            return {
                "emotion": "neutral",
                "confidence": 0.0,
                "scores": {label: 0.0 for label in EMOTION_LABELS},
            }

        # Parse result
        scores_list = result[0].get("scores", [])
        labels = result[0].get("labels", EMOTION_LABELS)

        scores = {}
        for i, label in enumerate(labels):
            normalized = label.lower().strip("/")
            if i < len(scores_list):
                scores[normalized] = float(scores_list[i])
            else:
                scores[normalized] = 0.0

        # Get top emotion
        top_emotion = max(scores, key=scores.get)
        top_confidence = scores[top_emotion]

        return {
            "emotion": top_emotion,
            "confidence": top_confidence,
            "scores": scores,
        }

    def predict_segments(
        self,
        audio: np.ndarray,
        segments: list[dict],
        sample_rate: int = 16000,
    ) -> list[dict]:
        """Predict emotions for multiple segments (e.g., from diarization).

        Args:
            audio: Full audio array (mono, float32)
            segments: List of dicts with 'start' and 'end' times in seconds
            sample_rate: Audio sample rate

        Returns:
            List of emotion results for each segment
        """
        if self.model is None:
            self.load()

        # Resample to 16kHz if needed
        if sample_rate != self.sample_rate:
            from scipy import signal

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = signal.resample(audio, num_samples)
            sample_rate = self.sample_rate

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        results = []
        for seg in segments:
            start_sample = int(seg["start"] * sample_rate)
            end_sample = int(seg["end"] * sample_rate)
            chunk = audio[start_sample:end_sample]

            # Skip very short segments
            if len(chunk) < int(0.3 * sample_rate):
                results.append(
                    {
                        "start": seg["start"],
                        "end": seg["end"],
                        "emotion": "neutral",
                        "confidence": 0.0,
                        "scores": {label: 0.0 for label in EMOTION_LABELS},
                    }
                )
                continue

            prediction = self.predict_emotion(chunk, sample_rate)
            results.append(
                {
                    "start": seg["start"],
                    "end": seg["end"],
                    **prediction,
                }
            )

        logger.info(f"Emotion2Vec+ processed {len(results)} segments")
        return results

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Unloaded Emotion2Vec+ model")


def load_emotion2vec() -> Emotion2VecWrapper:
    """Load Emotion2Vec+ model."""
    wrapper = Emotion2VecWrapper()
    wrapper.load()
    return wrapper
