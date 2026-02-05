"""
YAMNet Sound Event Detection

TensorFlow Hub YAMNet model for 521-class sound event detection.
"""

import logging

import numpy as np

from app.core.constants import YAMNET_TOTAL_CLASSES

logger = logging.getLogger(__name__)

# YAMNet class names (loaded lazily)
_class_names: list[str] | None = None


def get_class_names() -> list[str]:
    """Get YAMNet class names."""
    global _class_names
    if _class_names is None:
        try:
            import csv

            import tensorflow_hub as hub

            # Load class map
            model = hub.load("https://tfhub.dev/google/yamnet/1")
            class_map_path = model.class_map_path().numpy().decode("utf-8")

            with open(class_map_path) as f:
                reader = csv.DictReader(f)
                _class_names = [row["display_name"] for row in reader]

            logger.info(f"Loaded {len(_class_names)} YAMNet class names")

        except Exception as e:
            logger.error(f"Failed to load YAMNet class names: {e}")
            _class_names = [f"class_{i}" for i in range(YAMNET_TOTAL_CLASSES)]

    return _class_names


class YAMNetWrapper:
    """
    Wrapper for YAMNet sound event detection.
    """

    def __init__(self):
        """Initialize YAMNet wrapper."""
        self.model = None
        self.sample_rate = 16000  # YAMNet requires 16kHz

    def load(self):
        """Load the YAMNet model."""
        import tensorflow_hub as hub

        logger.info("Loading YAMNet model from TF Hub")

        try:
            self.model = hub.load("https://tfhub.dev/google/yamnet/1")
            logger.info("YAMNet model loaded")

        except Exception as e:
            logger.error(f"Failed to load YAMNet: {e}")
            raise

    def detect_events(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
        confidence_threshold: float = 0.3,
        min_duration: float = 0.1,
    ) -> list[dict]:
        """
        Detect sound events in audio.

        Args:
            audio: Audio array (mono)
            sample_rate: Audio sample rate
            confidence_threshold: Minimum confidence for detection
            min_duration: Minimum event duration in seconds

        Returns:
            List of detected events with start, end, label, confidence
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

        # Normalize
        audio = audio.astype(np.float32)
        if np.max(np.abs(audio)) > 0:
            audio = audio / np.max(np.abs(audio))

        # Run YAMNet
        scores, embeddings, spectrogram = self.model(audio)
        scores = scores.numpy()

        # Get class names
        class_names = get_class_names()

        # Process scores frame by frame
        frame_duration = 0.48  # YAMNet uses 0.48s frames with 0.24s hop
        frame_hop = 0.24

        events = []
        current_events: dict[str, dict] = {}

        for frame_idx, frame_scores in enumerate(scores):
            frame_time = frame_idx * frame_hop

            # Get detections above threshold
            detections = np.where(frame_scores >= confidence_threshold)[0]

            # Update current events
            detected_classes = set()
            for class_idx in detections:
                class_name = class_names[class_idx]
                confidence = float(frame_scores[class_idx])
                detected_classes.add(class_name)

                if class_name not in current_events:
                    # Start new event
                    current_events[class_name] = {
                        "label": class_name,
                        "start": frame_time,
                        "end": frame_time + frame_duration,
                        "confidences": [confidence],
                    }
                else:
                    # Extend existing event
                    current_events[class_name]["end"] = frame_time + frame_duration
                    current_events[class_name]["confidences"].append(confidence)

            # End events that are no longer detected
            ended_events = [name for name in current_events if name not in detected_classes]

            for name in ended_events:
                event = current_events.pop(name)
                duration = event["end"] - event["start"]
                if duration >= min_duration:
                    events.append(
                        {
                            "label": event["label"],
                            "category": self._get_category(event["label"]),
                            "start": event["start"],
                            "end": event["end"],
                            "confidence": float(np.mean(event["confidences"])),
                        }
                    )

        # End remaining events
        for _name, event in current_events.items():
            duration = event["end"] - event["start"]
            if duration >= min_duration:
                events.append(
                    {
                        "label": event["label"],
                        "category": self._get_category(event["label"]),
                        "start": event["start"],
                        "end": event["end"],
                        "confidence": float(np.mean(event["confidences"])),
                    }
                )

        # Sort by start time
        events.sort(key=lambda x: x["start"])

        logger.info(f"Detected {len(events)} events")
        return events

    def _get_category(self, label: str) -> str:
        """Get category for a YAMNet class."""
        # Simple category mapping based on AudioSet ontology
        categories = {
            "Speech": "Human",
            "Music": "Music",
            "Singing": "Music",
            "Dog": "Animal",
            "Cat": "Animal",
            "Bird": "Animal",
            "Vehicle": "Vehicle",
            "Car": "Vehicle",
            "Engine": "Vehicle",
            "Explosion": "Impact",
            "Gunshot": "Impact",
            "Water": "Nature",
            "Rain": "Nature",
            "Wind": "Nature",
            "Thunder": "Nature",
            "Silence": "Ambient",
        }

        for keyword, category in categories.items():
            if keyword.lower() in label.lower():
                return category

        return "Other"

    def get_top_classes(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
        top_k: int = 10,
    ) -> list[tuple[str, float]]:
        """
        Get top predicted classes for audio.

        Args:
            audio: Audio array
            sample_rate: Sample rate
            top_k: Number of top classes to return

        Returns:
            List of (class_name, confidence) tuples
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

        # Run YAMNet
        scores, _, _ = self.model(audio)
        scores = scores.numpy()

        # Average scores across frames
        mean_scores = np.mean(scores, axis=0)

        # Get top-k
        top_indices = np.argsort(mean_scores)[-top_k:][::-1]
        class_names = get_class_names()

        results = []
        for idx in top_indices:
            results.append((class_names[idx], float(mean_scores[idx])))

        return results

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None
            logger.info("Unloaded YAMNet model")


def load_yamnet() -> YAMNetWrapper:
    """Load YAMNet model."""
    wrapper = YAMNetWrapper()
    wrapper.load()
    return wrapper
