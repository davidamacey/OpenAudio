"""
AST Sound Event Detection

Audio Spectrogram Transformer for 527-class AudioSet sound event detection.
Model: MIT/ast-finetuned-audioset-10-10-0.4593 via HuggingFace transformers.
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)


class ASTWrapper:
    """Wrapper for AST sound event detection."""

    def __init__(self, model_name: str = "MIT/ast-finetuned-audioset-10-10-0.4593"):
        """Initialize AST wrapper.

        Args:
            model_name: HuggingFace model name
        """
        self.model = None
        self.feature_extractor = None
        self.model_name = model_name
        self.sample_rate = 16000

    def load(self):
        """Load the AST model."""
        import torch
        from transformers import ASTFeatureExtractor, ASTForAudioClassification

        logger.info(f"Loading AST model: {self.model_name}")

        try:
            self.feature_extractor = ASTFeatureExtractor.from_pretrained(self.model_name)
            self.model = ASTForAudioClassification.from_pretrained(self.model_name)
            self.model.eval()

            if torch.cuda.is_available():
                self.model = self.model.cuda()

            logger.info("AST model loaded")

        except Exception as e:
            logger.error(f"Failed to load AST: {e}")
            raise

    def detect_events(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
        confidence_threshold: float = 0.3,
        min_duration: float = 0.1,
    ) -> list[dict]:
        """Detect sound events using sliding window.

        Args:
            audio: Audio array (mono, float32)
            sample_rate: Audio sample rate
            confidence_threshold: Minimum confidence for detection
            min_duration: Minimum event duration in seconds

        Returns:
            List of detected events with label, category, start, end, confidence
        """
        import torch

        from app.ml.models.audioset_utils import get_category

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

        # Total audio duration for clamping event boundaries
        audio_duration = len(audio) / sample_rate

        # Sliding window (1s window, 0.5s hop)
        window_size = int(1.0 * sample_rate)
        hop_size = int(0.5 * sample_rate)

        events = []
        current_events: dict[str, dict] = {}
        device = next(self.model.parameters()).device

        with torch.inference_mode():
            for start_sample in range(0, len(audio), hop_size):
                end_sample = min(start_sample + window_size, len(audio))
                chunk = audio[start_sample:end_sample]

                # Pad if too short
                if len(chunk) < window_size:
                    chunk = np.pad(chunk, (0, window_size - len(chunk)))

                frame_time = start_sample / sample_rate

                # Extract features and run inference
                inputs = self.feature_extractor(
                    chunk,
                    sampling_rate=self.sample_rate,
                    return_tensors="pt",
                )
                input_values = inputs.input_values.to(device)
                logits = self.model(input_values).logits
                probs = torch.sigmoid(logits).squeeze(0).cpu().numpy()

                # Get detections above threshold
                detected_classes = set()
                for class_idx in range(len(probs)):
                    if probs[class_idx] >= confidence_threshold:
                        label = self.model.config.id2label.get(class_idx, f"class_{class_idx}")
                        confidence = float(probs[class_idx])
                        detected_classes.add(label)

                        # Clamp end time to audio duration
                        end_time = min(frame_time + 1.0, audio_duration)

                        if label not in current_events:
                            current_events[label] = {
                                "label": label,
                                "start": frame_time,
                                "end": end_time,
                                "confidences": [confidence],
                            }
                        else:
                            current_events[label]["end"] = end_time
                            current_events[label]["confidences"].append(confidence)

                # End events no longer detected
                ended = [name for name in current_events if name not in detected_classes]
                for name in ended:
                    event = current_events.pop(name)
                    duration = event["end"] - event["start"]
                    if duration >= min_duration:
                        events.append(
                            {
                                "label": event["label"],
                                "category": get_category(event["label"]),
                                "start": event["start"],
                                "end": event["end"],
                                "confidence": float(np.mean(event["confidences"])),
                            }
                        )

        # End remaining events
        for event in current_events.values():
            duration = event["end"] - event["start"]
            if duration >= min_duration:
                events.append(
                    {
                        "label": event["label"],
                        "category": get_category(event["label"]),
                        "start": event["start"],
                        "end": min(event["end"], audio_duration),
                        "confidence": float(np.mean(event["confidences"])),
                    }
                )

        events.sort(key=lambda x: x["start"])
        logger.info(f"AST detected {len(events)} events")
        return events

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            del self.feature_extractor
            self.model = None
            self.feature_extractor = None
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Unloaded AST model")


def load_ast() -> ASTWrapper:
    """Load AST model."""
    wrapper = ASTWrapper()
    wrapper.load()
    return wrapper
