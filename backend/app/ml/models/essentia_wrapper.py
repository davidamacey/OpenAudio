"""
Essentia Audio Features

Essentia library for comprehensive audio feature extraction.
"""

import logging

import numpy as np

from app.core.constants import AudioMetricType

logger = logging.getLogger(__name__)


class EssentiaWrapper:
    """
    Wrapper for Essentia audio feature extraction.
    """

    def __init__(self):
        """Initialize Essentia wrapper."""
        self._essentia = None

    def _load_essentia(self):
        """Lazy load Essentia."""
        if self._essentia is None:
            try:
                import essentia.standard as es

                self._essentia = es
                logger.info("Essentia loaded")
            except ImportError:
                logger.error("essentia package not installed")
                raise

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
        self._load_essentia()
        es = self._essentia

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

        # Frame-based features
        if any(
            f in features
            for f in [
                AudioMetricType.SPECTRAL_CENTROID,
                AudioMetricType.SPECTRAL_BANDWIDTH,
                AudioMetricType.SPECTRAL_ROLLOFF,
                AudioMetricType.MFCC,
            ]
        ):
            # Extract spectrum for each frame
            spectrum_frames = []
            mfcc_frames = []

            windowing = es.Windowing(type="hann")
            spectrum = es.Spectrum()
            mfcc = es.MFCC()

            for frame in es.FrameGenerator(audio, frameSize=frame_size, hopSize=hop_size):
                windowed = windowing(frame)
                spec = spectrum(windowed)
                spectrum_frames.append(spec)

                if AudioMetricType.MFCC in features:
                    _, mfcc_coeffs = mfcc(spec)
                    mfcc_frames.append(mfcc_coeffs)

            spectrum_frames = np.array(spectrum_frames)

            # Spectral centroid
            if AudioMetricType.SPECTRAL_CENTROID in features:
                centroid = es.SpectralCentroidTime()
                centroids = [centroid(spec) for spec in spectrum_frames]
                results[AudioMetricType.SPECTRAL_CENTROID] = float(np.mean(centroids))

            # Spectral bandwidth (using spread)
            if AudioMetricType.SPECTRAL_BANDWIDTH in features:
                # Approximate bandwidth using standard deviation of spectrum
                bandwidths = [np.std(spec) for spec in spectrum_frames]
                results[AudioMetricType.SPECTRAL_BANDWIDTH] = float(np.mean(bandwidths))

            # Spectral rolloff
            if AudioMetricType.SPECTRAL_ROLLOFF in features:
                rolloff = es.RollOff()
                rolloffs = [rolloff(spec) for spec in spectrum_frames]
                results[AudioMetricType.SPECTRAL_ROLLOFF] = float(np.mean(rolloffs))

            # MFCC
            if AudioMetricType.MFCC in features:
                mfcc_frames = np.array(mfcc_frames)
                results[AudioMetricType.MFCC] = np.mean(mfcc_frames, axis=0).tolist()

        # RMS
        if AudioMetricType.RMS in features:
            rms = es.RMS()
            results[AudioMetricType.RMS] = float(rms(audio))

        # Peak
        if AudioMetricType.PEAK in features:
            results[AudioMetricType.PEAK] = float(np.max(np.abs(audio)))

        # Zero crossing rate
        if AudioMetricType.ZERO_CROSSING_RATE in features:
            zcr = es.ZeroCrossingRate()
            results[AudioMetricType.ZERO_CROSSING_RATE] = float(zcr(audio))

        # Chroma
        if AudioMetricType.CHROMA in features:
            chroma = es.Chromagram(sampleRate=sample_rate)
            chroma_frames = []
            for frame in es.FrameGenerator(audio, frameSize=frame_size, hopSize=hop_size):
                c = chroma(frame)
                chroma_frames.append(c)
            chroma_frames = np.array(chroma_frames)
            results[AudioMetricType.CHROMA] = np.mean(chroma_frames, axis=0).tolist()

        # Tempo
        if AudioMetricType.TEMPO in features:
            try:
                rhythm_extractor = es.RhythmExtractor2013(method="multifeature")
                bpm, beats, _, _, _ = rhythm_extractor(audio)
                results[AudioMetricType.TEMPO] = float(bpm)
                results["beat_count"] = len(beats)
            except Exception as e:
                logger.warning(f"Tempo extraction failed: {e}")
                results[AudioMetricType.TEMPO] = None

        # Dynamic range
        if AudioMetricType.DYNAMIC_RANGE in features:
            dr = es.DynamicComplexity()
            complexity, loudness = dr(audio)
            results[AudioMetricType.DYNAMIC_RANGE] = float(loudness)

        logger.info(f"Extracted {len(results)} features")
        return results

    def extract_key(
        self,
        audio: np.ndarray,
        _sample_rate: int = 44100,
    ) -> dict:
        """
        Detect musical key.

        Args:
            audio: Audio array
            sample_rate: Sample rate

        Returns:
            Dictionary with key, scale, and confidence
        """
        self._load_essentia()
        es = self._essentia

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        try:
            key_extractor = es.KeyExtractor()
            key, scale, strength = key_extractor(audio)

            return {
                "key": key,
                "scale": scale,
                "confidence": float(strength),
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
        Extract loudness metrics (EBU R128 style).

        Args:
            audio: Audio array
            sample_rate: Sample rate

        Returns:
            Dictionary with loudness metrics
        """
        self._load_essentia()
        es = self._essentia

        # Convert to mono if stereo
        if len(audio.shape) > 1:
            audio = np.mean(audio, axis=1)

        audio = audio.astype(np.float32)

        try:
            loudness = es.Loudness()
            integrated = loudness(audio)

            # Peak and RMS
            rms = es.RMS()(audio)
            peak = float(np.max(np.abs(audio)))

            # Approximate LUFS (simplified)
            lufs = 20 * np.log10(rms + 1e-10) - 0.691

            return {
                "integrated_loudness": float(integrated),
                "rms": float(rms),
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


# Global instance
essentia_wrapper = EssentiaWrapper()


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
