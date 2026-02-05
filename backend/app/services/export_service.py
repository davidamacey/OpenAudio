"""
Export Service

Audio export with format conversion.
"""

import logging
import os
import subprocess

import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)


class ExportService:
    """
    Service for exporting and converting audio files.
    """

    def __init__(self):
        """Initialize export service."""
        self.ffmpeg_path = "ffmpeg"  # Assumes ffmpeg is in PATH

    def extract_region(
        self,
        input_path: str,
        output_path: str,
        start_time: float,
        end_time: float,
        sample_rate: int | None = None,
        bit_depth: int = 16,
    ) -> str:
        """
        Extract a time region from an audio file.

        Args:
            input_path: Input audio file path
            output_path: Output audio file path
            start_time: Start time in seconds
            end_time: End time in seconds
            sample_rate: Output sample rate (None = keep original)
            bit_depth: Output bit depth

        Returns:
            Output file path
        """
        # Read audio
        audio, sr = sf.read(input_path)

        # Convert to requested sample rate if needed
        if sample_rate and sample_rate != sr:
            from scipy import signal

            num_samples = int(len(audio) * sample_rate / sr)
            audio = signal.resample(audio, num_samples)
            sr = sample_rate

        # Calculate sample indices
        start_sample = int(start_time * sr)
        end_sample = int(end_time * sr)

        # Clamp to valid range
        start_sample = max(0, start_sample)
        end_sample = min(len(audio), end_sample)

        # Extract region
        region = audio[start_sample:end_sample]

        # Determine subtype based on bit depth
        subtype: str | None = f"PCM_{bit_depth}"
        if output_path.endswith(".mp3") or output_path.endswith(".ogg"):
            subtype = None  # Let soundfile determine

        # Write output
        sf.write(output_path, region, sr, subtype=subtype)

        logger.info(f"Extracted region {start_time:.2f}-{end_time:.2f}s to {output_path}")
        return output_path

    def merge_segments(
        self,
        input_path: str,
        segments: list[tuple[float, float]],
        output_path: str,
        sample_rate: int | None = None,
        crossfade_ms: int = 10,
    ) -> str:
        """
        Merge multiple segments from an audio file.

        Args:
            input_path: Input audio file path
            segments: List of (start, end) tuples in seconds
            output_path: Output file path
            sample_rate: Output sample rate
            crossfade_ms: Crossfade duration between segments

        Returns:
            Output file path
        """
        # Read audio
        audio, sr = sf.read(input_path)

        if sample_rate and sample_rate != sr:
            from scipy import signal

            num_samples = int(len(audio) * sample_rate / sr)
            audio = signal.resample(audio, num_samples)
            sr = sample_rate

        crossfade_samples = int(crossfade_ms * sr / 1000)

        # Extract segments
        extracted = []
        for start, end in segments:
            start_sample = int(start * sr)
            end_sample = int(end * sr)
            start_sample = max(0, start_sample)
            end_sample = min(len(audio), end_sample)
            extracted.append(audio[start_sample:end_sample])

        if not extracted:
            raise ValueError("No valid segments to merge")

        # Merge with crossfade
        merged = extracted[0]
        for segment in extracted[1:]:
            if len(merged) > crossfade_samples and len(segment) > crossfade_samples:
                # Apply crossfade
                fade_out = np.linspace(1, 0, crossfade_samples)
                fade_in = np.linspace(0, 1, crossfade_samples)

                if len(merged.shape) > 1:
                    fade_out = fade_out.reshape(-1, 1)
                    fade_in = fade_in.reshape(-1, 1)

                merged[-crossfade_samples:] *= fade_out
                segment[:crossfade_samples] *= fade_in

                # Overlap-add
                merged[-crossfade_samples:] += segment[:crossfade_samples]
                merged = np.concatenate([merged, segment[crossfade_samples:]])
            else:
                merged = np.concatenate([merged, segment])

        # Write output
        sf.write(output_path, merged, sr)

        logger.info(f"Merged {len(segments)} segments to {output_path}")
        return output_path

    def convert_format(
        self,
        input_path: str,
        output_path: str,
        sample_rate: int | None = None,
        _bit_depth: int = 16,
        codec: str | None = None,
    ) -> str:
        """
        Convert audio to a different format.

        Args:
            input_path: Input audio file path
            output_path: Output audio file path
            sample_rate: Output sample rate
            bit_depth: Output bit depth (for PCM formats)
            codec: Output codec (auto-detected from extension if not provided)

        Returns:
            Output file path
        """
        # Build ffmpeg command
        cmd = [self.ffmpeg_path, "-y", "-i", input_path]

        # Sample rate
        if sample_rate:
            cmd.extend(["-ar", str(sample_rate)])

        # Codec
        if codec:
            cmd.extend(["-acodec", codec])
        else:
            ext = os.path.splitext(output_path)[1].lower()
            codecs = {
                ".wav": "pcm_s16le",
                ".mp3": "libmp3lame",
                ".flac": "flac",
                ".ogg": "libvorbis",
                ".m4a": "aac",
                ".aac": "aac",
            }
            if ext in codecs:
                cmd.extend(["-acodec", codecs[ext]])

        cmd.append(output_path)

        # Run conversion
        result = subprocess.run(  # nosec B603
            cmd,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            logger.error(f"FFmpeg error: {result.stderr}")
            raise RuntimeError(f"FFmpeg conversion failed: {result.stderr}")

        logger.info(f"Converted {input_path} to {output_path}")
        return output_path

    def apply_gain(
        self,
        input_path: str,
        output_path: str,
        gain_db: float,
    ) -> str:
        """
        Apply gain to an audio file.

        Args:
            input_path: Input audio file path
            output_path: Output audio file path
            gain_db: Gain in decibels

        Returns:
            Output file path
        """
        # Read audio
        audio, sr = sf.read(input_path)

        # Apply gain
        gain_linear = 10 ** (gain_db / 20)
        audio = audio * gain_linear

        # Clip to prevent clipping
        audio = np.clip(audio, -1.0, 1.0)

        # Write output
        sf.write(output_path, audio, sr)

        logger.info(f"Applied {gain_db}dB gain to {output_path}")
        return output_path

    def normalize(
        self,
        input_path: str,
        output_path: str,
        target_lufs: float = -16.0,
    ) -> str:
        """
        Normalize audio to target loudness.

        Args:
            input_path: Input audio file path
            output_path: Output audio file path
            target_lufs: Target integrated loudness in LUFS

        Returns:
            Output file path
        """
        # Use ffmpeg loudnorm filter
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-i",
            input_path,
            "-af",
            f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11",
            output_path,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)  # nosec B603

        if result.returncode != 0:
            logger.error(f"Normalization error: {result.stderr}")
            raise RuntimeError(f"Normalization failed: {result.stderr}")

        logger.info(f"Normalized {input_path} to {target_lufs} LUFS")
        return output_path


# Global service instance
export_service = ExportService()
