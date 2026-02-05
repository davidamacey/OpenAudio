"""
Audio Alignment Service

Provides audio alignment functionality via cross-correlation.
"""

import logging

import numpy as np
from scipy import signal

logger = logging.getLogger(__name__)


class AlignmentService:
    """
    Service for aligning audio signals using cross-correlation.

    Useful for:
    - Aligning multi-microphone recordings
    - Syncing audio with video
    - Finding offsets between recordings of the same event
    """

    def __init__(self, sample_rate: int = 16000):
        """
        Initialize alignment service.

        Args:
            sample_rate: Audio sample rate for processing
        """
        self.sample_rate = sample_rate

    def compute_cross_correlation(
        self,
        signal1: np.ndarray,
        signal2: np.ndarray,
        max_lag_seconds: float = 10.0,
    ) -> tuple[np.ndarray, np.ndarray]:
        """
        Compute cross-correlation between two signals.

        Args:
            signal1: First audio signal
            signal2: Second audio signal
            max_lag_seconds: Maximum lag to consider in seconds

        Returns:
            Tuple of (correlation values, lag values in samples)
        """
        max_lag_samples = int(max_lag_seconds * self.sample_rate)

        # Normalize signals
        signal1 = signal1 / (np.std(signal1) + 1e-10)
        signal2 = signal2 / (np.std(signal2) + 1e-10)

        # Compute cross-correlation
        correlation = signal.correlate(signal1, signal2, mode="full")

        # Get lag values
        lags = signal.correlation_lags(len(signal1), len(signal2), mode="full")

        # Limit to max lag
        center = len(lags) // 2
        start = max(0, center - max_lag_samples)
        end = min(len(lags), center + max_lag_samples)

        return correlation[start:end], lags[start:end]

    def find_offset(
        self,
        reference: np.ndarray,
        target: np.ndarray,
        max_lag_seconds: float = 10.0,
    ) -> tuple[float, float]:
        """
        Find the time offset between two audio signals.

        Args:
            reference: Reference audio signal
            target: Target audio signal to align
            max_lag_seconds: Maximum lag to consider

        Returns:
            Tuple of (offset in seconds, correlation confidence)
            Positive offset means target starts after reference.
        """
        correlation, lags = self.compute_cross_correlation(reference, target, max_lag_seconds)

        # Find peak correlation
        peak_idx = np.argmax(np.abs(correlation))
        offset_samples = lags[peak_idx]
        offset_seconds = offset_samples / self.sample_rate

        # Calculate confidence (normalized correlation at peak)
        confidence = np.abs(correlation[peak_idx]) / len(reference)

        logger.info(f"Found offset: {offset_seconds:.3f}s with confidence {confidence:.3f}")

        return offset_seconds, confidence

    def align_signals(
        self,
        reference: np.ndarray,
        target: np.ndarray,
        max_lag_seconds: float = 10.0,
    ) -> tuple[np.ndarray, np.ndarray, float]:
        """
        Align two audio signals by finding and applying the offset.

        Args:
            reference: Reference audio signal
            target: Target audio signal to align
            max_lag_seconds: Maximum lag to consider

        Returns:
            Tuple of (aligned reference, aligned target, offset in seconds)
            Both signals are trimmed to have the same length.
        """
        offset_seconds, confidence = self.find_offset(reference, target, max_lag_seconds)
        offset_samples = int(offset_seconds * self.sample_rate)

        if offset_samples > 0:
            # Target starts after reference
            aligned_reference = reference[offset_samples:]
            aligned_target = target[: len(aligned_reference)]
        elif offset_samples < 0:
            # Target starts before reference
            aligned_target = target[-offset_samples:]
            aligned_reference = reference[: len(aligned_target)]
        else:
            aligned_reference = reference
            aligned_target = target

        # Ensure same length
        min_length = min(len(aligned_reference), len(aligned_target))
        aligned_reference = aligned_reference[:min_length]
        aligned_target = aligned_target[:min_length]

        return aligned_reference, aligned_target, offset_seconds

    def align_to_reference(
        self,
        reference: np.ndarray,
        signals: list[np.ndarray],
        max_lag_seconds: float = 10.0,
    ) -> tuple[list[np.ndarray], list[float]]:
        """
        Align multiple signals to a reference.

        Args:
            reference: Reference audio signal
            signals: List of signals to align
            max_lag_seconds: Maximum lag to consider

        Returns:
            Tuple of (list of aligned signals, list of offsets)
        """
        aligned_signals = []
        offsets = []

        for i, sig in enumerate(signals):
            logger.info(f"Aligning signal {i + 1}/{len(signals)}")
            _, aligned_sig, offset = self.align_signals(reference, sig, max_lag_seconds)
            aligned_signals.append(aligned_sig)
            offsets.append(offset)

        return aligned_signals, offsets

    def find_common_region(
        self,
        signals: list[np.ndarray],
        offsets: list[float],
    ) -> tuple[float, float]:
        """
        Find the common time region across all aligned signals.

        Args:
            signals: List of audio signals
            offsets: List of offsets (in seconds) for each signal

        Returns:
            Tuple of (start_time, end_time) in seconds
        """
        durations = [len(s) / self.sample_rate for s in signals]

        # Find the latest start and earliest end
        latest_start = max(offsets)
        earliest_end = min(
            offset + duration for offset, duration in zip(offsets, durations, strict=False)
        )

        return latest_start, earliest_end


def align_audio_files(
    file_paths: list[str],
    reference_index: int = 0,
    sample_rate: int = 16000,
    max_lag_seconds: float = 10.0,
) -> dict:
    """
    Align multiple audio files to a reference.

    Args:
        file_paths: List of paths to audio files
        reference_index: Index of the reference file
        sample_rate: Sample rate for processing
        max_lag_seconds: Maximum lag to consider

    Returns:
        Dictionary with alignment results
    """
    import soundfile as sf

    # Load audio files
    signals = []
    for path in file_paths:
        audio, sr = sf.read(path)
        if sr != sample_rate:
            from scipy import signal as sig

            num_samples = int(len(audio) * sample_rate / sr)
            audio = sig.resample(audio, num_samples)
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)
        signals.append(audio)

    # Get reference
    reference = signals[reference_index]
    other_signals = [s for i, s in enumerate(signals) if i != reference_index]

    # Align signals
    service = AlignmentService(sample_rate)
    aligned, offsets = service.align_to_reference(reference, other_signals, max_lag_seconds)

    # Insert reference at its position
    all_offsets = []
    j = 0
    for i in range(len(signals)):
        if i == reference_index:
            all_offsets.append(0.0)
        else:
            all_offsets.append(offsets[j])
            j += 1

    # Find common region
    start_time, end_time = service.find_common_region(signals, all_offsets)

    return {
        "offsets": all_offsets,
        "reference_index": reference_index,
        "common_region": {
            "start": start_time,
            "end": end_time,
            "duration": end_time - start_time,
        },
        "file_count": len(file_paths),
    }
