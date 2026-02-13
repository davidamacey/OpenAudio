"""
Silero VAD v6

Voice Activity Detection using Silero VAD with ONNX runtime.
CPU-only, <100MB RAM, <1ms per chunk.
"""

import logging

import numpy as np

logger = logging.getLogger(__name__)


class SileroVADWrapper:
    """Wrapper for Silero VAD voice activity detection."""

    def __init__(self, threshold: float = 0.35):
        """Initialize Silero VAD wrapper.

        Args:
            threshold: Speech detection threshold (0-1)
        """
        self.model = None
        self.threshold = threshold
        self.sample_rate = 16000

    def load(self):
        """Load the Silero VAD model."""
        logger.info("Loading Silero VAD model")

        try:
            from silero_vad import load_silero_vad

            self.model = load_silero_vad(onnx=True)
            logger.info("Silero VAD model loaded (ONNX)")

        except Exception as e:
            logger.error(f"Failed to load Silero VAD: {e}")
            raise

    def detect_speech(
        self,
        audio: np.ndarray,
        sample_rate: int = 16000,
        threshold: float | None = None,
        min_speech_duration_ms: int = 250,
        min_silence_duration_ms: int = 100,
    ) -> list[dict]:
        """Detect speech segments in audio.

        Args:
            audio: Audio array (mono, float32)
            sample_rate: Audio sample rate
            threshold: Speech detection threshold (overrides default)
            min_speech_duration_ms: Minimum speech duration in milliseconds
            min_silence_duration_ms: Minimum silence between speech segments in ms

        Returns:
            List of segments with start, end, confidence, is_speech
        """
        import torch
        from silero_vad import get_speech_timestamps

        if self.model is None:
            self.load()

        # Resample to 16kHz if needed
        if sample_rate != self.sample_rate:
            from scipy import signal as sig

            num_samples = int(len(audio) * self.sample_rate / sample_rate)
            audio = sig.resample(audio, num_samples)
            sample_rate = self.sample_rate

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Convert to torch tensor
        audio_tensor = torch.from_numpy(audio.astype(np.float32))

        # Normalize
        if audio_tensor.abs().max() > 0:
            audio_tensor = audio_tensor / audio_tensor.abs().max()

        used_threshold = threshold if threshold is not None else self.threshold

        # Get speech timestamps
        speech_timestamps = get_speech_timestamps(
            audio_tensor,
            self.model,
            threshold=used_threshold,
            sampling_rate=sample_rate,
            min_speech_duration_ms=min_speech_duration_ms,
            min_silence_duration_ms=min_silence_duration_ms,
            return_seconds=True,
        )

        # Debug logging for speech timestamps
        logger.debug(
            f"Silero VAD get_speech_timestamps returned {len(speech_timestamps)} raw segments"
        )
        if speech_timestamps:
            logger.debug(
                f"First speech timestamp keys: {list(speech_timestamps[0].keys())}, "
                f"values: {speech_timestamps[0]}"
            )

        # Normalize keys: some Silero versions use 'start_sample'/'end_sample'
        # instead of 'start'/'end'
        normalized_timestamps = []
        for ts in speech_timestamps:
            normalized = {}
            if "start" in ts:
                normalized["start"] = ts["start"]
            elif "start_sample" in ts:
                normalized["start"] = ts["start_sample"] / sample_rate
            else:
                logger.warning(f"Unknown speech timestamp format: {ts}")
                continue

            if "end" in ts:
                normalized["end"] = ts["end"]
            elif "end_sample" in ts:
                normalized["end"] = ts["end_sample"] / sample_rate
            else:
                logger.warning(f"Unknown speech timestamp format: {ts}")
                continue

            normalized_timestamps.append(normalized)

        speech_timestamps = normalized_timestamps

        # Build result with both speech and silence segments
        total_duration = len(audio) / sample_rate
        segments = []
        prev_end = 0.0

        for ts in speech_timestamps:
            start = ts["start"]
            end = ts["end"]

            # Add silence segment before speech (if gap exists)
            if start > prev_end + 0.01:
                segments.append(
                    {
                        "start": prev_end,
                        "end": start,
                        "confidence": 1.0 - used_threshold,
                        "is_speech": False,
                    }
                )

            # Add speech segment
            segments.append(
                {
                    "start": start,
                    "end": end,
                    "confidence": used_threshold,
                    "is_speech": True,
                }
            )

            prev_end = end

        # Add trailing silence
        if prev_end < total_duration - 0.01:
            segments.append(
                {
                    "start": prev_end,
                    "end": total_duration,
                    "confidence": 1.0 - used_threshold,
                    "is_speech": False,
                }
            )

        logger.info(
            f"Silero VAD detected {sum(1 for s in segments if s['is_speech'])} speech segments, "
            f"{sum(1 for s in segments if not s['is_speech'])} silence segments"
        )
        return segments

    def unload(self):
        """Unload the model."""
        if self.model is not None:
            del self.model
            self.model = None
            logger.info("Unloaded Silero VAD model")


def load_silero_vad() -> SileroVADWrapper:
    """Load Silero VAD model."""
    wrapper = SileroVADWrapper()
    wrapper.load()
    return wrapper
