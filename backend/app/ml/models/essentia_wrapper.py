"""
Audio Feature Extraction

Comprehensive audio feature extraction using librosa.
Originally used Essentia, migrated to librosa for Python 3.13 compatibility.
"""

import logging

import librosa
import numpy as np

from app.core.constants import AudioMetricType

logger = logging.getLogger(__name__)


class AudioFeatureExtractor:
    """
    Audio feature extraction using librosa.
    """

    def extract_features(
        self,
        audio: np.ndarray,
        sample_rate: int = 44100,
        features: list[str] | None = None,
        frame_size: int = 2048,
        hop_size: int = 1024,
    ) -> dict:
        """
        Extract audio features.

        Args:
            audio: Audio array (mono)
            sample_rate: Audio sample rate
            features: List of features to extract (default: all)
            frame_size: Analysis frame size
            hop_size: Analysis hop size

        Returns:
            Dictionary of extracted features
        """
        # Default to all features
        if features is None:
            features = [
                AudioMetricType.RMS,
                AudioMetricType.PEAK,
                AudioMetricType.SPECTRAL_CENTROID,
                AudioMetricType.SPECTRAL_BANDWIDTH,
                AudioMetricType.SPECTRAL_ROLLOFF,
                AudioMetricType.ZERO_CROSSING_RATE,
                AudioMetricType.MFCC,
                AudioMetricType.CHROMA,
                AudioMetricType.TEMPO,
            ]

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        # Ensure float32
        audio = audio.astype(np.float32)

        results = {}

        # Spectral centroid
        if AudioMetricType.SPECTRAL_CENTROID in features:
            centroid = librosa.feature.spectral_centroid(
                y=audio, sr=sample_rate, n_fft=frame_size, hop_length=hop_size
            )
            results[AudioMetricType.SPECTRAL_CENTROID] = float(np.mean(centroid))

        # Spectral bandwidth
        if AudioMetricType.SPECTRAL_BANDWIDTH in features:
            bandwidth = librosa.feature.spectral_bandwidth(
                y=audio, sr=sample_rate, n_fft=frame_size, hop_length=hop_size
            )
            results[AudioMetricType.SPECTRAL_BANDWIDTH] = float(np.mean(bandwidth))

        # Spectral rolloff
        if AudioMetricType.SPECTRAL_ROLLOFF in features:
            rolloff = librosa.feature.spectral_rolloff(
                y=audio, sr=sample_rate, n_fft=frame_size, hop_length=hop_size
            )
            results[AudioMetricType.SPECTRAL_ROLLOFF] = float(np.mean(rolloff))

        # MFCC
        if AudioMetricType.MFCC in features:
            mfcc = librosa.feature.mfcc(
                y=audio, sr=sample_rate, n_mfcc=13, n_fft=frame_size, hop_length=hop_size
            )
            results[AudioMetricType.MFCC] = np.mean(mfcc, axis=1).tolist()

        # RMS
        if AudioMetricType.RMS in features:
            rms = librosa.feature.rms(y=audio, frame_length=frame_size, hop_length=hop_size)
            results[AudioMetricType.RMS] = float(np.mean(rms))

        # Peak
        if AudioMetricType.PEAK in features:
            results[AudioMetricType.PEAK] = float(np.max(np.abs(audio)))

        # Zero crossing rate
        if AudioMetricType.ZERO_CROSSING_RATE in features:
            zcr = librosa.feature.zero_crossing_rate(
                y=audio, frame_length=frame_size, hop_length=hop_size
            )
            results[AudioMetricType.ZERO_CROSSING_RATE] = float(np.mean(zcr))

        # Chroma
        if AudioMetricType.CHROMA in features:
            chroma = librosa.feature.chroma_stft(
                y=audio, sr=sample_rate, n_fft=frame_size, hop_length=hop_size
            )
            results[AudioMetricType.CHROMA] = np.mean(chroma, axis=1).tolist()

        # Tempo
        if AudioMetricType.TEMPO in features:
            try:
                tempo, beats = librosa.beat.beat_track(y=audio, sr=sample_rate)
                results[AudioMetricType.TEMPO] = float(tempo)
                results["beat_count"] = len(beats)
            except Exception as e:
                logger.warning(f"Tempo extraction failed: {e}")
                results[AudioMetricType.TEMPO] = None

        # Dynamic range
        if AudioMetricType.DYNAMIC_RANGE in features:
            rms = librosa.feature.rms(y=audio)[0]
            if len(rms) > 0:
                dynamic_range = float(np.max(rms) - np.min(rms))
                results[AudioMetricType.DYNAMIC_RANGE] = dynamic_range
            else:
                results[AudioMetricType.DYNAMIC_RANGE] = 0.0

        logger.info(f"Extracted {len(results)} features")
        return results

    def extract_key(
        self,
        audio: np.ndarray,
        sample_rate: int = 44100,
    ) -> dict:
        """
        Detect musical key using chroma features.

        Args:
            audio: Audio array
            sample_rate: Sample rate

        Returns:
            Dictionary with key, scale, and confidence
        """
        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        try:
            # Extract chroma features
            chroma = librosa.feature.chroma_cqt(y=audio, sr=sample_rate)
            chroma_avg = np.mean(chroma, axis=1)

            # Key names
            key_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

            # Major and minor profiles (Krumhansl-Schmuckler)
            major_profile = np.array(
                [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
            )
            minor_profile = np.array(
                [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
            )

            # Correlate with all keys
            major_correlations = []
            minor_correlations = []

            for i in range(12):
                rotated_chroma = np.roll(chroma_avg, -i)
                major_corr = np.corrcoef(rotated_chroma, major_profile)[0, 1]
                minor_corr = np.corrcoef(rotated_chroma, minor_profile)[0, 1]
                major_correlations.append(major_corr)
                minor_correlations.append(minor_corr)

            # Find best key
            best_major_idx = np.argmax(major_correlations)
            best_minor_idx = np.argmax(minor_correlations)

            if major_correlations[best_major_idx] > minor_correlations[best_minor_idx]:
                key = key_names[best_major_idx]
                scale = "major"
                confidence = major_correlations[best_major_idx]
            else:
                key = key_names[best_minor_idx]
                scale = "minor"
                confidence = minor_correlations[best_minor_idx]

            return {
                "key": key,
                "scale": scale,
                "confidence": float(max(0, confidence)),
            }
        except Exception as e:
            logger.warning(f"Key detection failed: {e}")
            return {"key": None, "scale": None, "confidence": 0.0}

    def extract_loudness(
        self,
        audio: np.ndarray,
        _sample_rate: int = 44100,
    ) -> dict:
        """
        Extract loudness metrics.

        Args:
            audio: Audio array
            _sample_rate: Sample rate (unused, kept for API compatibility)

        Returns:
            Dictionary with loudness metrics
        """
        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        try:
            # RMS loudness
            rms_frames = librosa.feature.rms(y=audio)[0]
            rms = float(np.mean(rms_frames))

            # Peak
            peak = float(np.max(np.abs(audio)))

            # Integrated loudness (RMS-based approximation)
            integrated = float(np.sqrt(np.mean(audio**2)))

            # Approximate LUFS (simplified)
            lufs = 20 * np.log10(rms + 1e-10) - 0.691

            return {
                "integrated_loudness": integrated,
                "rms": rms,
                "peak": peak,
                "lufs_approx": float(lufs),
            }
        except Exception as e:
            logger.warning(f"Loudness extraction failed: {e}")
            return {}

    def compute_similarity(
        self,
        audio1: np.ndarray,
        audio2: np.ndarray,
        sample_rate: int = 44100,
    ) -> float:
        """
        Compute audio similarity based on features.

        Args:
            audio1: First audio array
            audio2: Second audio array
            sample_rate: Sample rate

        Returns:
            Similarity score (0-1)
        """
        # Extract features for both
        features1 = self.extract_features(audio1, sample_rate)
        features2 = self.extract_features(audio2, sample_rate)

        # Compare MFCC
        if AudioMetricType.MFCC in features1 and AudioMetricType.MFCC in features2:
            mfcc1 = np.array(features1[AudioMetricType.MFCC])
            mfcc2 = np.array(features2[AudioMetricType.MFCC])

            # Cosine similarity
            similarity = np.dot(mfcc1, mfcc2) / (
                np.linalg.norm(mfcc1) * np.linalg.norm(mfcc2) + 1e-10
            )

            # Scale to 0-1
            similarity = (similarity + 1) / 2
            return float(similarity)

        return 0.5  # Default if MFCC not available


# Global instance (for backward compatibility with existing imports)
essentia_wrapper = AudioFeatureExtractor()


def extract_audio_features(
    audio_path: str,
    features: list[str] | None = None,
) -> dict:
    """
    Extract features from an audio file.

    Args:
        audio_path: Path to audio file
        features: Features to extract

    Returns:
        Dictionary of features
    """
    import soundfile as sf

    audio, sr = sf.read(audio_path)
    return essentia_wrapper.extract_features(audio, sr, features)
