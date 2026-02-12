"""
YAMNet Sound Event Detection (PyTorch)

Uses torch_audioset's PyTorch port of YAMNet for 521-class sound event detection.
No TensorFlow dependency required.

Model weights: https://github.com/w-hc/torch_audioset/releases/download/v0.1/yamnet.pth
"""

import logging
import os
from pathlib import Path

import numpy as np
import torch

logger = logging.getLogger(__name__)

# YAMNet class names (loaded lazily from torch_audioset metadata)
_class_names: list[str] | None = None

# Weight download URL
YAMNET_WEIGHTS_URL = (
    "https://github.com/w-hc/torch_audioset/releases/download/v0.1/yamnet.pth"
)


def get_weights_path() -> Path:
    """Get path for cached YAMNet weights."""
    cache_dir = Path(os.environ.get("TORCH_HOME", Path.home() / ".cache" / "torch"))
    weights_dir = cache_dir / "hub" / "checkpoints"
    weights_dir.mkdir(parents=True, exist_ok=True)
    return weights_dir / "yamnet.pth"


def ensure_weights() -> Path:
    """Download YAMNet weights if not cached."""
    weights_path = get_weights_path()
    if weights_path.exists():
        logger.info(f"YAMNet weights already cached at {weights_path}")
        return weights_path

    logger.info(f"Downloading YAMNet weights from {YAMNET_WEIGHTS_URL}")
    torch.hub.download_url_to_file(YAMNET_WEIGHTS_URL, str(weights_path))
    logger.info(f"YAMNet weights saved to {weights_path}")
    return weights_path


def get_class_names() -> list[str]:
    """Get YAMNet class names from torch_audioset metadata."""
    global _class_names
    if _class_names is None:
        try:
            from torch_audioset.yamnet.model import yamnet_category_metadata

            meta = yamnet_category_metadata()
            _class_names = [entry["name"] for entry in meta]
            logger.info(f"Loaded {len(_class_names)} YAMNet class names")
        except Exception as e:
            logger.warning(f"Failed to load class names from torch_audioset: {e}")
            # Fallback: generate numbered class names
            _class_names = [f"class_{i}" for i in range(521)]

    return _class_names


class YAMNetWrapper:
    """
    Wrapper for YAMNet sound event detection using PyTorch (torch_audioset).
    """

    def __init__(self):
        """Initialize YAMNet wrapper."""
        self.model = None
        self.preprocessor = None
        self.sample_rate = 16000  # YAMNet requires 16kHz
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

    def load(self):
        """Load the YAMNet model."""
        from torch_audioset.data.torch_input_processing import WaveformToInput
        from torch_audioset.yamnet.model import yamnet

        logger.info("Loading PyTorch YAMNet model")

        try:
            # Ensure weights are downloaded
            ensure_weights()

            # Load pretrained model (uses torch.hub internally)
            self.model = yamnet(pretrained=True)
            self.model.to(self.device)
            self.model.eval()

            # Initialize preprocessor for mel spectrogram conversion
            self.preprocessor = WaveformToInput()

            logger.info(f"YAMNet model loaded on {self.device}")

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
            import torchaudio.functional as F

            waveform = torch.from_numpy(audio).float()
            if waveform.dim() == 1:
                waveform = waveform.unsqueeze(0)
            waveform = F.resample(waveform, sample_rate, self.sample_rate)
            audio = waveform.squeeze(0).numpy()
            sample_rate = self.sample_rate

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Normalize
        audio = audio.astype(np.float32)
        if np.max(np.abs(audio)) > 0:
            audio = audio / np.max(np.abs(audio))

        # Convert to tensor and preprocess to mel spectrogram patches
        waveform = torch.from_numpy(audio).float().unsqueeze(0)  # (1, samples)

        with torch.no_grad():
            # Preprocess: waveform -> mel spectrogram patches
            patches = self.preprocessor(waveform, self.sample_rate)
            # patches shape: (num_patches, 1, 96, 64) - mel spectrogram patches

            if patches.dim() == 3:
                patches = patches.unsqueeze(1)  # Add channel dim if missing

            patches = patches.to(self.device)

            # Run model on patches (batch inference)
            scores = self.model(patches, to_prob=True)  # (num_patches, 521)
            scores = scores.cpu().numpy()

        # Get class names
        class_names = get_class_names()

        # Process scores frame by frame
        # torch_audioset uses 0.96s analysis windows with 1.0s hop (PATCH_HOP_SECONDS)
        frame_duration = 0.96
        frame_hop = 1.0

        events = []
        current_events: dict[str, dict] = {}

        for frame_idx, frame_scores in enumerate(scores):
            frame_time = frame_idx * frame_hop

            # Get detections above threshold
            detections = np.where(frame_scores >= confidence_threshold)[0]

            # Update current events
            detected_classes = set()
            for class_idx in detections:
                if class_idx < len(class_names):
                    class_name = class_names[class_idx]
                else:
                    class_name = f"class_{class_idx}"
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
            ended_events = [
                name for name in current_events if name not in detected_classes
            ]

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

        # Clamp end times to audio duration
        audio_duration = len(audio) / sample_rate
        for event in events:
            event["end"] = min(event["end"], audio_duration)

        logger.info(f"Detected {len(events)} events")
        return events

    def _get_category(self, label: str) -> str:
        """Get category for a YAMNet class."""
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
            import torchaudio.functional as F

            waveform = torch.from_numpy(audio).float()
            if waveform.dim() == 1:
                waveform = waveform.unsqueeze(0)
            waveform = F.resample(waveform, sample_rate, self.sample_rate)
            audio = waveform.squeeze(0).numpy()

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Normalize
        audio = audio.astype(np.float32)
        if np.max(np.abs(audio)) > 0:
            audio = audio / np.max(np.abs(audio))

        waveform = torch.from_numpy(audio).float().unsqueeze(0)

        with torch.no_grad():
            patches = self.preprocessor(waveform, self.sample_rate)
            if patches.dim() == 3:
                patches = patches.unsqueeze(1)
            patches = patches.to(self.device)

            scores = self.model(patches, to_prob=True)
            scores = scores.cpu().numpy()

        # Average scores across frames
        mean_scores = np.mean(scores, axis=0)

        # Get top-k
        top_indices = np.argsort(mean_scores)[-top_k:][::-1]
        class_names = get_class_names()

        results = []
        for idx in top_indices:
            name = class_names[idx] if idx < len(class_names) else f"class_{idx}"
            results.append((name, float(mean_scores[idx])))

        return results

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None
            self.preprocessor = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Unloaded YAMNet model")


def load_yamnet() -> YAMNetWrapper:
    """Load YAMNet model."""
    wrapper = YAMNetWrapper()
    wrapper.load()
    return wrapper
