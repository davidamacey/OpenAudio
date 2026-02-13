"""
BEATs Sound Event Detection

Microsoft BEATs (Audio Pre-Training with Acoustic Tokenizers) model
for 527-class AudioSet sound event detection.

Model: BEATs_iter3_plus_AS2M - iter3 pre-trained, fine-tuned on AudioSet-2M.
"""

import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


class BEATsWrapper:
    """Wrapper for BEATs sound event detection."""

    def __init__(self, checkpoint_path: str | None = None):
        """Initialize BEATs wrapper.

        Args:
            checkpoint_path: Path to BEATs checkpoint (.pt file).
                           If None, uses default from MODEL_CACHE_DIR.
        """
        self.model = None
        self.cfg = None
        self.label_dict = None
        self.sample_rate = 16000
        self.checkpoint_path = checkpoint_path

    def load(self):
        """Load the BEATs model."""
        import os

        import torch

        if self.checkpoint_path is None:
            # Use cache directory (matches Docker volume mount)
            # Prefer the fine-tuned checkpoint (has classifier head for 527 classes)
            beats_cache = os.path.expanduser("~/.cache/beats")
            finetuned = Path(beats_cache) / "BEATs_iter3_finetuned_on_AS2M_cpt1.pt"
            default_checkpoint = Path(beats_cache) / "BEATs_iter3_plus_AS2M.pt"
            self.checkpoint_path = str(finetuned if finetuned.exists() else default_checkpoint)

        logger.info(f"Loading BEATs model from {self.checkpoint_path}")

        try:
            # BEATs uses its own module for model definition
            from app.ml.models.beats_module import BEATs, BEATsConfig

            checkpoint = torch.load(self.checkpoint_path, map_location="cpu", weights_only=False)
            self.cfg = BEATsConfig(checkpoint["cfg"])

            if not self.cfg.finetuned_model:
                logger.warning(
                    "BEATs loaded with pre-trained checkpoint (no classifier head). "
                    "Event detection requires a fine-tuned checkpoint like "
                    "BEATs_iter3_plus_AS2M.pt or BEATs_iter3_finetuned_on_AS2M_cpt1.pt"
                )

            self.model = BEATs(self.cfg)
            self.model.load_state_dict(checkpoint["model"])
            self.model.eval()

            # Move to GPU if available
            if torch.cuda.is_available():
                self.model = self.model.cuda()

            # Build index→display_name mapping using checkpoint MIDs + CSV
            # The checkpoint's label_dict maps model output indices to AudioSet
            # MIDs (e.g. {0: "/m/078jl"}). The CSV maps MID→display_name.
            # We combine them so label_dict[str(class_idx)] → display_name.
            checkpoint_mids = checkpoint.get("label_dict", {})
            self.label_dict = {}
            self._load_audioset_labels(checkpoint_mids)

            logger.info("BEATs model loaded")

        except Exception as e:
            logger.error(f"Failed to load BEATs: {e}")
            raise

    def _load_audioset_labels(self, checkpoint_mids: dict | None = None):
        """Load AudioSet labels, mapping model output indices to display names.

        If checkpoint_mids is provided (index→MID from checkpoint), uses MID
        as the bridge to look up display names from the CSV. Otherwise falls
        back to direct CSV index→display_name mapping.
        """
        import csv
        import os

        # Try multiple possible locations for the CSV
        possible_paths = [
            "/app/models/beats/audioset_class_map.csv",
            "/app/models/yamnet/assets/yamnet_class_map.csv",
            os.path.expanduser("~/.cache/beats/audioset_class_map.csv"),
            os.path.expanduser("~/models/beats/audioset_class_map.csv"),
            os.path.expanduser("~/models/yamnet/assets/yamnet_class_map.csv"),
            "models/beats/audioset_class_map.csv",
            "models/yamnet/assets/yamnet_class_map.csv",
        ]

        csv_path = None
        for path in possible_paths:
            if os.path.exists(path):
                csv_path = path
                break

        if csv_path is None:
            logger.warning("AudioSet class map CSV not found, using class indices")
            return

        try:
            # Build MID→display_name and index→display_name from CSV
            mid_to_name: dict[str, str] = {}
            idx_to_name: dict[str, str] = {}
            with open(csv_path) as f:
                reader = csv.DictReader(f)
                for row in reader:
                    mid_to_name[row["mid"]] = row["display_name"]
                    idx_to_name[row["index"]] = row["display_name"]

            if checkpoint_mids:
                # Use checkpoint's index→MID to map model output → display name
                for idx, mid in checkpoint_mids.items():
                    name = mid_to_name.get(mid)
                    if name:
                        self.label_dict[str(idx)] = name
                logger.info(
                    f"Loaded {len(self.label_dict)}/{len(checkpoint_mids)} "
                    f"AudioSet labels via MID mapping from {csv_path}"
                )
            else:
                # Fallback: direct CSV index→display_name
                self.label_dict = idx_to_name
                logger.info(f"Loaded {len(self.label_dict)} AudioSet labels from {csv_path}")
        except Exception as e:
            logger.warning(f"Failed to load AudioSet labels: {e}")
            self.label_dict = {}

    def detect_events(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
        confidence_threshold: float = 0.5,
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

        # Sliding window parameters
        window_size = int(1.0 * sample_rate)  # 1 second windows
        hop_size = int(0.5 * sample_rate)  # 0.5 second hop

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

                # Run inference
                waveform = torch.from_numpy(chunk).unsqueeze(0).to(device)
                padding_mask = torch.zeros(1, waveform.shape[1], dtype=torch.bool, device=device)
                probs = self.model.extract_features(waveform, padding_mask=padding_mask)[0]

                if self.cfg and self.cfg.finetuned_model:
                    # Fine-tuned: output is (batch, num_classes) already sigmoid'd
                    probs = probs.squeeze(0).cpu().numpy()
                else:
                    # Pre-trained: output is (batch, time, embed_dim), needs reduction
                    probs = torch.sigmoid(probs).mean(dim=1).squeeze(0).cpu().numpy()

                # Ensure probs is a 1-D array (guard against 0-d scalars)
                probs = np.atleast_1d(probs)

                # Get detections above threshold
                detected_classes = set()
                for class_idx in range(len(probs)):
                    if probs[class_idx] >= confidence_threshold:
                        label = self.label_dict.get(str(class_idx), f"class_{class_idx}")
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

                # End events that are no longer detected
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
        logger.info(f"BEATs detected {len(events)} events")
        return events

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            logger.info("Unloaded BEATs model")


def load_beats() -> BEATsWrapper:
    """Load BEATs model."""
    wrapper = BEATsWrapper()
    wrapper.load()
    return wrapper
