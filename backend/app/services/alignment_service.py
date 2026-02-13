"""
Audio Alignment Service

Provides audio alignment functionality via cross-correlation, transient detection,
and recording timestamp alignment.
"""

import logging
from collections import Counter
from datetime import datetime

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

    def detect_transients(
        self,
        audio: np.ndarray,
        threshold: float = 0.8,
    ) -> list[tuple[float, float]]:
        """
        Detect transients (claps, clicks, sharp onsets) in an audio signal.

        Args:
            audio: Audio signal as numpy array
            threshold: Minimum peak strength in [0, 1] to consider a transient

        Returns:
            List of (timestamp_seconds, peak_strength) tuples
        """
        frame_size = self.sample_rate // 100  # 10ms frames

        # Compute energy envelope
        num_frames = len(audio) // frame_size
        if num_frames == 0:
            return []

        frames = audio[: num_frames * frame_size].reshape(num_frames, frame_size)
        energy = np.sum(frames**2, axis=1)

        # Compute onset strength as positive derivative of energy
        onset_strength = np.diff(energy)
        onset_strength = np.maximum(onset_strength, 0.0)

        # Normalize to [0, 1]
        max_val = np.max(onset_strength)
        if max_val > 0:
            onset_strength = onset_strength / max_val
        else:
            return []

        # Find peaks above threshold with minimum 100ms distance
        min_distance = int(0.1 * self.sample_rate / frame_size)
        peaks, properties = signal.find_peaks(
            onset_strength,
            height=threshold,
            distance=min_distance,
        )

        # Convert to (timestamp_seconds, peak_strength) tuples
        transients = []
        for peak_idx in peaks:
            timestamp = (peak_idx + 1) * frame_size / self.sample_rate  # +1 because of diff
            strength = float(onset_strength[peak_idx])
            transients.append((timestamp, strength))

        logger.info(f"Detected {len(transients)} transients above threshold {threshold}")
        return transients

    def align_by_transients(
        self,
        reference: np.ndarray,
        target: np.ndarray,
        max_lag_seconds: float = 10.0,
    ) -> tuple[float, float]:
        """
        Align two audio signals using transient detection (claps, clicks).

        Falls back to cross-correlation if transient matching fails.

        Args:
            reference: Reference audio signal
            target: Target audio signal to align
            max_lag_seconds: Maximum lag to consider in seconds

        Returns:
            Tuple of (offset_seconds, confidence)
            Positive offset means target starts after reference.
            Confidence is the fraction of consistently matched transient pairs.
        """
        ref_transients = self.detect_transients(reference)
        tgt_transients = self.detect_transients(target)

        # Fall back to cross-correlation if either has no transients
        if not ref_transients or not tgt_transients:
            logger.info("No transients detected, falling back to cross-correlation")
            return self.find_offset(reference, target, max_lag_seconds)

        # For each reference transient, find the closest target transient within max_lag
        offsets = []
        for ref_time, _ in ref_transients:
            best_dist = float("inf")
            best_offset = None
            for tgt_time, _ in tgt_transients:
                offset = tgt_time - ref_time
                if abs(offset) <= max_lag_seconds and abs(offset) < best_dist:
                    best_dist = abs(offset)
                    best_offset = offset
            if best_offset is not None:
                offsets.append(best_offset)

        if not offsets:
            logger.info("No transient pairs within max_lag, falling back to cross-correlation")
            return self.find_offset(reference, target, max_lag_seconds)

        # Find the most common offset within 50ms tolerance
        tolerance = 0.05  # 50ms

        # Quantize offsets to 50ms bins for counting
        quantized = [round(o / tolerance) for o in offsets]
        counter = Counter(quantized)
        most_common_bin, count = counter.most_common(1)[0]

        # Collect all offsets that fall in the most common bin
        consistent_offsets = [
            o for o, q in zip(offsets, quantized, strict=False) if q == most_common_bin
        ]

        if not consistent_offsets:
            logger.info("No consistent transient pairs, falling back to cross-correlation")
            return self.find_offset(reference, target, max_lag_seconds)

        # Average the consistent offsets for a refined estimate
        offset_seconds = float(np.mean(consistent_offsets))
        confidence = len(consistent_offsets) / len(offsets)

        logger.info(
            f"Transient alignment: offset={offset_seconds:.3f}s, "
            f"confidence={confidence:.3f} ({len(consistent_offsets)}/{len(offsets)} pairs)"
        )

        return offset_seconds, confidence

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


def align_audio_files_by_transients(
    file_paths: list[str],
    reference_index: int = 0,
    sample_rate: int = 16000,
    max_lag_seconds: float = 10.0,
) -> dict:
    """
    Align multiple audio files to a reference using transient detection.

    Uses clap/click detection for alignment instead of cross-correlation.
    Falls back to cross-correlation if transient matching fails.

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

    # Align each signal to reference using transient detection
    service = AlignmentService(sample_rate)
    all_offsets = []
    for i in range(len(signals)):
        if i == reference_index:
            all_offsets.append(0.0)
        else:
            logger.info(f"Aligning signal {i} to reference using transients")
            offset, confidence = service.align_by_transients(reference, signals[i], max_lag_seconds)
            all_offsets.append(offset)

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


def align_by_timestamps(
    recording_timestamps: list[str | None],
    durations: list[float],
    reference_index: int = 0,
) -> dict:
    """
    Align audio files by their recording timestamps.

    Computes offsets based on the difference between each file's recording
    start time and the reference file's recording start time.

    Args:
        recording_timestamps: List of ISO 8601 timestamp strings (or None) per file.
            Files with None timestamps will get offset 0.0 with a warning.
        durations: Duration of each file in seconds.
        reference_index: Index of the reference file.

    Returns:
        Dictionary with alignment results including offsets and confidences.

    Raises:
        ValueError: If the reference file has no timestamp.
    """
    n = len(recording_timestamps)
    if n == 0:
        raise ValueError("No files provided")

    # Parse timestamps
    parsed: list[datetime | None] = []
    for ts_str in recording_timestamps:
        if ts_str is None:
            parsed.append(None)
            continue
        try:
            dt = datetime.fromisoformat(ts_str)
            parsed.append(dt)
        except (ValueError, TypeError):
            parsed.append(None)

    ref_ts = parsed[reference_index]
    if ref_ts is None:
        raise ValueError(f"Reference file (index {reference_index}) has no recording timestamp")

    offsets = []
    confidences = []
    for i in range(n):
        if i == reference_index:
            offsets.append(0.0)
            confidences.append(1.0)
            continue

        file_ts = parsed[i]
        if file_ts is None:
            offsets.append(0.0)
            confidences.append(0.0)
            logger.warning(f"File {i} has no recording timestamp, using offset 0.0")
            continue

        # Offset = how many seconds file i started after the reference
        delta = (file_ts - ref_ts).total_seconds()
        offsets.append(delta)
        confidences.append(1.0)

    # Compute common region
    latest_start = max(offsets)
    earliest_end = min(offset + dur for offset, dur in zip(offsets, durations, strict=False))

    return {
        "offsets": offsets,
        "confidences": confidences,
        "reference_index": reference_index,
        "common_region": {
            "start": latest_start,
            "end": earliest_end,
            "duration": max(0.0, earliest_end - latest_start),
        },
        "file_count": n,
    }
