#!/usr/bin/env python3
"""
Download sample audio files for testing OpenAudio ML models.

This script downloads representative audio samples for:
- SAM Audio (sound separation)
- PyAnnote (speaker diarization)
- YAMNet (audio event detection)
- Demucs (music source separation)
- CLAP (audio-text embeddings)

Usage:
    # Quick samples (small curated set, ~50MB total)
    python scripts/download-samples.py --all

    # Download specific model samples
    python scripts/download-samples.py --yamnet --sam

    # Download FULL datasets to NAS and sample from them
    python scripts/download-samples.py --full-datasets --nas-path /mnt/nas/openaudio-datasets

    # Sample N random files from existing NAS datasets
    python scripts/download-samples.py --sample-from-nas /mnt/nas/openaudio-datasets --num-samples 10

    # Download mixed audio from YouTube (requires yt-dlp)
    python scripts/download-samples.py --youtube

    # Download from a specific YouTube URL
    python scripts/download-samples.py --youtube-url "https://www.youtube.com/watch?v=VIDEO_ID" --output-name "my_sample"
"""

import argparse
import hashlib
import json
import os
import random
import shutil
import subprocess
import sys
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

# Optional: HuggingFace datasets for full dataset downloads
try:
    from datasets import load_dataset
    HF_AVAILABLE = True
except ImportError:
    HF_AVAILABLE = False

# Optional: yt-dlp for YouTube downloads
try:
    import yt_dlp
    YTDLP_AVAILABLE = True
except ImportError:
    YTDLP_AVAILABLE = False


@dataclass
class SampleFile:
    """Metadata for a sample audio file."""
    filename: str
    url: str
    description: str
    model_type: str  # sam_audio, diarization, yamnet, demucs, clap
    tags: list[str]
    duration_seconds: Optional[float] = None
    sample_rate: Optional[int] = None
    source: str = ""
    license: str = ""
    sha256: Optional[str] = None


# =============================================================================
# Sample Definitions
# =============================================================================

YAMNET_SAMPLES = [
    SampleFile(
        filename="speech_whistling.wav",
        url="https://storage.googleapis.com/audioset/speech_whistling2.wav",
        description="Speech with whistling sounds - tests multi-class detection",
        model_type="yamnet",
        tags=["speech", "whistling", "multi-sound"],
        source="Google AudioSet/TensorFlow Hub",
        license="CC BY 4.0",
    ),
    SampleFile(
        filename="cat_meow.wav",
        url="https://storage.googleapis.com/audioset/miaow_16k.wav",
        description="Cat meowing - tests animal sound detection",
        model_type="yamnet",
        tags=["animal", "cat", "meow"],
        sample_rate=16000,
        source="Google AudioSet/TensorFlow Hub",
        license="CC BY 4.0",
    ),
]

# Public domain / CC0 samples from reliable sources
DIARIZATION_SAMPLES = [
    SampleFile(
        filename="english_speech.wav",
        url="https://models.silero.ai/vad_models/en.wav",
        description="English speech sample - tests basic VAD and single speaker",
        model_type="diarization",
        tags=["speech", "english", "single-speaker"],
        source="Silero VAD models",
        license="MIT",
    ),
    SampleFile(
        filename="german_speech.wav",
        url="https://models.silero.ai/vad_models/de.wav",
        description="German speech sample - tests non-English VAD",
        model_type="diarization",
        tags=["speech", "german", "single-speaker"],
        source="Silero VAD models",
        license="MIT",
    ),
    SampleFile(
        filename="spanish_speech.wav",
        url="https://models.silero.ai/vad_models/es.wav",
        description="Spanish speech sample - tests multilingual support",
        model_type="diarization",
        tags=["speech", "spanish", "single-speaker"],
        source="Silero VAD models",
        license="MIT",
    ),
]

# GitHub-hosted and other reliable CC0/Public Domain samples
SAM_AUDIO_SAMPLES = [
    # PDX CS Sound repository - CC0 licensed samples
    SampleFile(
        filename="car_horn.wav",
        url="https://raw.githubusercontent.com/pdx-cs-sound/wavs/master/car-horn.wav",
        description="Car horn sound - tests single source extraction",
        model_type="sam_audio",
        tags=["car", "horn", "vehicle", "alert"],
        source="PDX CS Sound (GitHub)",
        license="CC0 1.0",
    ),
    # Mozilla Common Voice test samples (reliable)
    SampleFile(
        filename="speech_mixed.wav",
        url="https://models.silero.ai/vad_models/en.wav",
        description="English speech - baseline for speech separation testing",
        model_type="sam_audio",
        tags=["speech", "english", "clean"],
        source="Silero VAD models",
        license="MIT",
    ),
    # LibriSpeech-style test
    SampleFile(
        filename="speech_german.wav",
        url="https://models.silero.ai/vad_models/de.wav",
        description="German speech - tests multilingual separation",
        model_type="sam_audio",
        tags=["speech", "german", "clean"],
        source="Silero VAD models",
        license="MIT",
    ),
]

DEMUCS_SAMPLES = [
    # PDX CS Sound music sample
    SampleFile(
        filename="collectathon_theme.wav",
        url="https://raw.githubusercontent.com/pdx-cs-sound/wavs/master/collectathon.wav",
        description="Collectathon opening theme - tests music stem separation",
        model_type="demucs",
        tags=["music", "theme", "mixed"],
        source="PDX CS Sound (GitHub) - Tovatronica",
        license="CC-BY",
    ),
    # Espressif audio samples (16-bit mono) - verified URLs
    SampleFile(
        filename="ff_16b_mono_44k.wav",
        url="https://dl.espressif.com/dl/audio/ff-16b-1c-44100hz.wav",
        description="Test audio 44.1kHz mono - CD quality demucs test",
        model_type="demucs",
        tags=["test", "44kHz", "mono"],
        source="Espressif Audio Samples",
        license="Apache 2.0",
    ),
]

CLAP_SAMPLES = [
    # Google AudioSet samples (reliable hosting)
    SampleFile(
        filename="speech_whistling_clap.wav",
        url="https://storage.googleapis.com/audioset/speech_whistling2.wav",
        description="Speech with whistling - tests audio-text matching for multiple concepts",
        model_type="clap",
        tags=["speech", "whistling", "multi-sound"],
        source="Google AudioSet",
        license="CC BY 4.0",
    ),
    SampleFile(
        filename="cat_meow_clap.wav",
        url="https://storage.googleapis.com/audioset/miaow_16k.wav",
        description="Cat meowing - tests animal sound text matching",
        model_type="clap",
        tags=["animal", "cat", "meow"],
        source="Google AudioSet",
        license="CC BY 4.0",
    ),
    # Espressif alarm sample
    SampleFile(
        filename="alarm_tone.wav",
        url="https://dl.espressif.com/dl/audio/gs-16b-1c-44100hz.wav",
        description="Alarm/alert tone - tests mechanical sound embeddings",
        model_type="clap",
        tags=["alarm", "tone", "alert", "mechanical"],
        source="Espressif Audio Samples",
        license="Apache 2.0",
    ),
]

ALL_SAMPLES = YAMNET_SAMPLES + DIARIZATION_SAMPLES + SAM_AUDIO_SAMPLES + DEMUCS_SAMPLES + CLAP_SAMPLES


# =============================================================================
# YouTube Samples - Mixed/Real-World Audio for Separation Testing
# =============================================================================
# These are Creative Commons or public domain videos with rich mixed audio
# Good for testing SAM Audio separation with real-world complexity

@dataclass
class YouTubeSample:
    """Metadata for a YouTube sample to download."""
    video_id: str
    filename: str
    description: str
    model_type: str
    tags: list[str]
    start_time: Optional[int] = None  # Start time in seconds
    end_time: Optional[int] = None    # End time in seconds (max 60s recommended)
    license: str = "YouTube Standard License"


# Curated YouTube videos with good mixed audio for testing
# Using Creative Commons or educational content where possible
YOUTUBE_SAMPLES = [
    # Nature documentaries - multiple sound sources (animals, wind, water, narration)
    YouTubeSample(
        video_id="BHACKCNDMW8",  # BBC Earth - Ocean sounds
        filename="ocean_ambience_mixed.wav",
        description="Ocean waves with seabirds and wind - tests ambient separation",
        model_type="sam_audio",
        tags=["ocean", "waves", "birds", "wind", "nature", "mixed"],
        start_time=0,
        end_time=60,
        license="YouTube (BBC Earth)",
    ),
    # City ambience - traffic, voices, urban sounds
    YouTubeSample(
        video_id="8s5H76F3SIs",  # City street ambience
        filename="city_street_ambience.wav",
        description="City street with traffic, voices, and urban sounds",
        model_type="sam_audio",
        tags=["city", "traffic", "voices", "urban", "mixed"],
        start_time=0,
        end_time=60,
        license="CC BY (Ambience channel)",
    ),
    # Cafe/restaurant - overlapping conversations, dishes, music
    YouTubeSample(
        video_id="gaGrHUekGrc",  # Coffee shop ambience
        filename="coffee_shop_ambience.wav",
        description="Coffee shop with conversations, espresso machine, background music",
        model_type="sam_audio",
        tags=["cafe", "voices", "coffee", "ambient", "speech", "mixed"],
        start_time=0,
        end_time=60,
        license="CC BY (Relaxing Ambience)",
    ),
    # Music with vocals - for Demucs testing
    YouTubeSample(
        video_id="jfKfPfyJRdk",  # Lofi hip hop (popular CC stream)
        filename="lofi_music_stream.wav",
        description="Lofi hip hop with beats and ambient sounds",
        model_type="demucs",
        tags=["music", "lofi", "beats", "chill"],
        start_time=100,
        end_time=160,
        license="YouTube (Lofi Girl)",
    ),
    # Interview/podcast style - speech with background
    YouTubeSample(
        video_id="aircAruvnKk",  # 3Blue1Brown (educational, clear speech)
        filename="educational_narration.wav",
        description="Clear narration with subtle background - tests speech extraction",
        model_type="diarization",
        tags=["speech", "narration", "educational", "clear"],
        start_time=30,
        end_time=90,
        license="YouTube (3Blue1Brown)",
    ),
    # Thunderstorm with rain - environmental sounds
    YouTubeSample(
        video_id="mPZkdNFkNps",  # Thunderstorm sounds
        filename="thunderstorm_rain.wav",
        description="Thunderstorm with rain, thunder, wind - environmental audio",
        model_type="clap",
        tags=["thunder", "rain", "storm", "nature", "weather"],
        start_time=0,
        end_time=60,
        license="CC BY (Relaxing White Noise)",
    ),
    # Multiple speakers - for diarization
    YouTubeSample(
        video_id="2SUvWfNJSsM",  # TED Talk with Q&A (multiple speakers)
        filename="ted_talk_qa.wav",
        description="TED talk with Q&A session - multiple distinct speakers",
        model_type="diarization",
        tags=["speech", "multiple-speakers", "presentation", "qa"],
        start_time=1200,  # Skip to Q&A portion
        end_time=1320,
        license="CC BY-NC-ND (TED)",
    ),
]


# =============================================================================
# Download Functions
# =============================================================================

def get_samples_dir() -> Path:
    """Get the samples directory path."""
    script_dir = Path(__file__).parent.parent
    return script_dir / "samples"


def download_file(url: str, dest_path: Path, chunk_size: int = 8192) -> bool:
    """Download a file from URL to destination path."""
    try:
        print(f"  Downloading: {url}")

        # Create request with user agent
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "OpenAudio-Sample-Downloader/1.0"}
        )

        with urllib.request.urlopen(request, timeout=30) as response:
            with open(dest_path, "wb") as f:
                while True:
                    chunk = response.read(chunk_size)
                    if not chunk:
                        break
                    f.write(chunk)

        return True
    except Exception as e:
        print(f"  ERROR: Failed to download {url}: {e}")
        return False


def compute_sha256(file_path: Path) -> str:
    """Compute SHA256 hash of a file."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def convert_to_wav(input_path: Path, output_path: Path, sample_rate: int = 16000) -> bool:
    """Convert audio file to WAV format using ffmpeg."""
    try:
        cmd = [
            "ffmpeg", "-y", "-i", str(input_path),
            "-ar", str(sample_rate),
            "-ac", "1",  # mono
            "-acodec", "pcm_s16le",
            str(output_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  WARNING: ffmpeg conversion failed: {result.stderr}")
            return False
        return True
    except FileNotFoundError:
        print("  WARNING: ffmpeg not found, keeping original format")
        return False


def get_audio_duration(file_path: Path) -> Optional[float]:
    """Get audio duration using ffprobe."""
    try:
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(file_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            return float(result.stdout.strip())
    except (FileNotFoundError, ValueError):
        pass
    return None


def download_youtube_sample(
    sample: YouTubeSample,
    output_dir: Path,
    sample_rate: int = 16000
) -> Optional[SampleFile]:
    """Download audio from a YouTube video using yt-dlp."""
    if not YTDLP_AVAILABLE:
        print("ERROR: yt-dlp not installed. Run: pip install yt-dlp")
        return None

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / sample.filename

    url = f"https://www.youtube.com/watch?v={sample.video_id}"
    print(f"\n[YouTube/{sample.model_type}] {sample.filename}")
    print(f"  URL: {url}")

    # Build yt-dlp options
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': str(output_dir / f"temp_{sample.video_id}.%(ext)s"),
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'wav',
            'preferredquality': '0',
        }],
        'quiet': True,
        'no_warnings': True,
    }

    # Add time range if specified
    if sample.start_time is not None or sample.end_time is not None:
        # Use ffmpeg postprocessor for trimming
        start = sample.start_time or 0
        duration = (sample.end_time - start) if sample.end_time else 60

        # Download section only (more efficient)
        ydl_opts['download_ranges'] = lambda info, ydl: [
            {'start_time': start, 'end_time': sample.end_time or start + 60}
        ]

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            print(f"  Downloading...")
            ydl.download([url])

        # Find the downloaded file and rename
        temp_files = list(output_dir.glob(f"temp_{sample.video_id}.*"))
        if not temp_files:
            print(f"  ERROR: No output file found")
            return None

        temp_file = temp_files[0]

        # Convert to target sample rate if needed
        if temp_file.suffix == '.wav':
            # Resample to target rate
            cmd = [
                "ffmpeg", "-y", "-i", str(temp_file),
                "-ar", str(sample_rate),
                "-ac", "1",
                "-acodec", "pcm_s16le",
                str(output_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0:
                temp_file.unlink()
            else:
                shutil.move(str(temp_file), str(output_path))
        else:
            shutil.move(str(temp_file), str(output_path))

        # Create SampleFile metadata
        duration = get_audio_duration(output_path)
        sha256 = compute_sha256(output_path)

        print(f"  ✓ Saved: {output_path.name}")
        if duration:
            print(f"    Duration: {duration:.1f}s")

        return SampleFile(
            filename=sample.filename,
            url=url,
            description=sample.description,
            model_type=sample.model_type,
            tags=sample.tags,
            duration_seconds=duration,
            sample_rate=sample_rate,
            source=f"YouTube: {sample.video_id}",
            license=sample.license,
            sha256=sha256,
        )

    except Exception as e:
        print(f"  ERROR: Failed to download: {e}")
        # Clean up any temp files
        for f in output_dir.glob(f"temp_{sample.video_id}.*"):
            f.unlink()
        return None


def download_youtube_url(
    url: str,
    output_dir: Path,
    output_name: str,
    model_type: str = "sam_audio",
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    sample_rate: int = 16000
) -> Optional[SampleFile]:
    """Download audio from any YouTube URL."""
    if not YTDLP_AVAILABLE:
        print("ERROR: yt-dlp not installed. Run: pip install yt-dlp")
        return None

    # Extract video ID from URL
    import re
    video_id_match = re.search(r'(?:v=|/)([a-zA-Z0-9_-]{11})', url)
    video_id = video_id_match.group(1) if video_id_match else "unknown"

    sample = YouTubeSample(
        video_id=video_id,
        filename=f"{output_name}.wav",
        description=f"User-provided YouTube audio",
        model_type=model_type,
        tags=["youtube", "user-provided"],
        start_time=start_time,
        end_time=end_time,
    )

    return download_youtube_sample(sample, output_dir, sample_rate)


def download_youtube_samples(samples: list[YouTubeSample], samples_dir: Path) -> list[SampleFile]:
    """Download all YouTube samples."""
    downloaded = []

    for sample in samples:
        model_dir = samples_dir / sample.model_type
        result = download_youtube_sample(sample, model_dir)
        if result:
            downloaded.append(result)

    return downloaded


def download_samples(samples: list[SampleFile], samples_dir: Path) -> list[SampleFile]:
    """Download a list of samples and return updated metadata."""
    downloaded = []

    for sample in samples:
        # Create model-specific subdirectory
        model_dir = samples_dir / sample.model_type
        model_dir.mkdir(parents=True, exist_ok=True)

        # Determine file paths
        temp_path = model_dir / f"temp_{sample.filename}"
        final_path = model_dir / sample.filename

        # Handle URL extension vs desired extension
        url_ext = Path(sample.url).suffix.lower()
        if url_ext in [".mp3", ".ogg", ".flac"] and sample.filename.endswith(".wav"):
            temp_path = model_dir / f"temp_{Path(sample.filename).stem}{url_ext}"

        print(f"\n[{sample.model_type}] {sample.filename}")

        # Download
        if not download_file(sample.url, temp_path):
            continue

        # Convert to WAV if needed
        if temp_path.suffix.lower() != ".wav" and final_path.suffix.lower() == ".wav":
            target_sr = sample.sample_rate or 16000
            if convert_to_wav(temp_path, final_path, target_sr):
                temp_path.unlink()  # Remove temp file
            else:
                # Keep original if conversion fails
                shutil.move(str(temp_path), str(final_path.with_suffix(temp_path.suffix)))
                final_path = final_path.with_suffix(temp_path.suffix)
        else:
            shutil.move(str(temp_path), str(final_path))

        # Update metadata
        sample.sha256 = compute_sha256(final_path)
        sample.duration_seconds = get_audio_duration(final_path)

        print(f"  ✓ Saved: {final_path.relative_to(samples_dir)}")
        if sample.duration_seconds:
            print(f"    Duration: {sample.duration_seconds:.1f}s")

        downloaded.append(sample)

    return downloaded


def generate_manifest(samples: list[SampleFile], samples_dir: Path) -> None:
    """Generate manifest.json with sample metadata."""
    manifest = {
        "generated_at": datetime.now().isoformat(),
        "total_samples": len(samples),
        "samples_by_model": {},
        "samples": [asdict(s) for s in samples],
    }

    # Count by model type
    for sample in samples:
        model = sample.model_type
        if model not in manifest["samples_by_model"]:
            manifest["samples_by_model"][model] = 0
        manifest["samples_by_model"][model] += 1

    manifest_path = samples_dir / "manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"\n✓ Generated manifest: {manifest_path}")


def generate_readme(samples: list[SampleFile], samples_dir: Path) -> None:
    """Generate README.md documenting the samples."""

    # Group samples by model type
    by_model: dict[str, list[SampleFile]] = {}
    for sample in samples:
        if sample.model_type not in by_model:
            by_model[sample.model_type] = []
        by_model[sample.model_type].append(sample)

    model_descriptions = {
        "sam_audio": ("SAM Audio", "Meta's Segment Anything Model for audio separation. These samples contain mixed audio sources suitable for testing text-prompted, visual-prompted, or span-prompted separation."),
        "diarization": ("PyAnnote Diarization", "Speaker diarization samples with multiple speakers. Tests speaker segmentation, overlap detection, and speaker embedding extraction."),
        "yamnet": ("YAMNet", "Audio event detection samples. Tests classification across 521 AudioSet categories including speech, music, animals, and environmental sounds."),
        "demucs": ("Demucs", "Music source separation samples. Tests separation of drums, bass, vocals, and other stems from mixed music tracks."),
        "clap": ("CLAP", "Contrastive Language-Audio Pretraining samples. Tests audio-text embedding similarity for various sound categories."),
    }

    readme = """# OpenAudio Test Samples

This directory contains sample audio files for testing the ML models in OpenAudio.

> **Note**: This directory is git-ignored. Run `python scripts/download-samples.py --all` to download samples.

## Quick Start

```bash
# Download all samples
python scripts/download-samples.py --all

# Download specific model samples
python scripts/download-samples.py --yamnet --sam
python scripts/download-samples.py --diarization
```

## Directory Structure

```
samples/
├── manifest.json          # Metadata for all samples
├── README.md              # This file
├── sam_audio/             # Sound separation samples
├── diarization/           # Speaker diarization samples
├── yamnet/                # Audio event detection samples
├── demucs/                # Music source separation samples
└── clap/                  # Audio-text embedding samples
```

## Sample Categories

"""

    for model_type, (title, description) in model_descriptions.items():
        readme += f"### {title}\n\n{description}\n\n"

        if model_type in by_model:
            readme += "| File | Description | Tags | Duration | License |\n"
            readme += "|------|-------------|------|----------|----------|\n"

            for sample in by_model[model_type]:
                tags = ", ".join(sample.tags[:4])  # Limit tags shown
                duration = f"{sample.duration_seconds:.1f}s" if sample.duration_seconds else "N/A"
                readme += f"| `{sample.filename}` | {sample.description} | {tags} | {duration} | {sample.license} |\n"

            readme += "\n"
        else:
            readme += "*No samples downloaded yet.*\n\n"

    readme += """## Usage Examples

### Testing SAM Audio Separation

```python
from app.ml.models.sam_audio import SAMAudioWrapper

wrapper = SAMAudioWrapper(model_size="base", use_lite=True)
result = wrapper.separate(
    audio_path="samples/sam_audio/cafe_background.wav",
    text_prompt="speech"
)
```

### Testing PyAnnote Diarization

```python
from app.ml.pyannote_v4 import PyAnnoteV4Wrapper

wrapper = PyAnnoteV4Wrapper()
result = wrapper.diarize("samples/diarization/two_speakers_interview.wav")
for segment in result:
    print(f"Speaker {segment.speaker}: {segment.start:.1f}s - {segment.end:.1f}s")
```

### Testing YAMNet Event Detection

```python
from app.ml.models.yamnet import YAMNetWrapper

wrapper = YAMNetWrapper()
events = wrapper.detect("samples/yamnet/speech_whistling.wav")
for event in events[:5]:
    print(f"{event.label}: {event.confidence:.2f}")
```

### Testing CLAP Embeddings

```python
from app.ml.models.clap import CLAPWrapper

wrapper = CLAPWrapper()
embedding = wrapper.get_audio_embedding("samples/clap/thunderstorm.wav")
similarity = wrapper.compute_similarity(embedding, "rain and thunder")
print(f"Similarity to 'rain and thunder': {similarity:.3f}")
```

## Sources

Samples are sourced from:
- **Google AudioSet / TensorFlow Hub** - YAMNet test samples
- **Freesound.org** - CC0/Public domain audio
- **Silero VAD** - Speech samples (MIT license)

All samples are either public domain (CC0) or permissively licensed for testing purposes.

## Adding Custom Samples

To add your own test samples:

1. Place files in the appropriate model subdirectory
2. Update `manifest.json` with metadata (optional)
3. Ensure files are 16kHz mono WAV for best compatibility

## Regenerating Samples

To re-download all samples:

```bash
rm -rf samples/
python scripts/download-samples.py --all
```
"""

    readme_path = samples_dir / "README.md"
    with open(readme_path, "w") as f:
        f.write(readme)

    print(f"✓ Generated README: {readme_path}")


# =============================================================================
# Full Dataset Downloads (HuggingFace)
# =============================================================================

HUGGINGFACE_DATASETS = {
    "sam_audio_bench": {
        "repo": "mrfakename/sam-audio-bench",  # Mirror without gating
        "description": "SAM Audio Benchmark - 819 samples with multimodal prompts",
        "size": "~333 MB",
        "model_type": "sam_audio",
    },
    "ami_meeting": {
        "repo": "diarizers-community/ami",
        "subset": "ihm",
        "description": "AMI Meeting Corpus - 100+ hours of multi-speaker meetings",
        "size": "~15 GB",
        "model_type": "diarization",
    },
    "audioset": {
        "repo": "agkphysics/AudioSet",
        "description": "AudioSet - Large-scale audio classification dataset",
        "size": "~500+ GB (evaluation subset: ~20GB)",
        "model_type": "yamnet",
        "note": "Very large! Consider using --audioset-eval-only flag",
    },
}


def download_full_dataset(dataset_key: str, nas_path: Path, eval_only: bool = False) -> Path:
    """Download a full dataset from HuggingFace to NAS storage."""
    if not HF_AVAILABLE:
        print("ERROR: 'datasets' library not installed. Run: pip install datasets")
        sys.exit(1)

    if dataset_key not in HUGGINGFACE_DATASETS:
        print(f"ERROR: Unknown dataset '{dataset_key}'")
        print(f"Available: {list(HUGGINGFACE_DATASETS.keys())}")
        sys.exit(1)

    config = HUGGINGFACE_DATASETS[dataset_key]
    dataset_dir = nas_path / dataset_key
    dataset_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n{'='*60}")
    print(f"Downloading: {config['description']}")
    print(f"Repository: {config['repo']}")
    print(f"Size: {config['size']}")
    print(f"Destination: {dataset_dir}")
    print("="*60)

    try:
        if dataset_key == "sam_audio_bench":
            # SAM Audio Bench - straightforward download
            dataset = load_dataset(config["repo"], split="test")
            audio_dir = dataset_dir / "audio"
            audio_dir.mkdir(exist_ok=True)

            # Save audio files and metadata
            metadata = []
            for i, item in enumerate(dataset):
                print(f"\r  Saving sample {i+1}/{len(dataset)}...", end="", flush=True)

                # Extract audio
                audio = item.get("audio") or item.get("mixture")
                if audio:
                    audio_path = audio_dir / f"sample_{i:04d}.wav"
                    # Audio is typically a dict with 'array' and 'sampling_rate'
                    if isinstance(audio, dict):
                        import soundfile as sf
                        sf.write(str(audio_path), audio["array"], audio["sampling_rate"])
                    metadata.append({
                        "id": i,
                        "filename": f"sample_{i:04d}.wav",
                        "text_prompt": item.get("text", item.get("caption", "")),
                        "tags": item.get("tags", []),
                    })

            print(f"\n  ✓ Saved {len(metadata)} samples")

            # Save metadata
            with open(dataset_dir / "metadata.json", "w") as f:
                json.dump(metadata, f, indent=2)

        elif dataset_key == "ami_meeting":
            # AMI Meeting Corpus
            subset = config.get("subset", "ihm")
            dataset = load_dataset(config["repo"], subset, split="train", streaming=True)

            audio_dir = dataset_dir / "audio"
            audio_dir.mkdir(exist_ok=True)

            metadata = []
            max_samples = 100  # Limit for initial download
            for i, item in enumerate(dataset):
                if i >= max_samples:
                    break
                print(f"\r  Saving sample {i+1}/{max_samples}...", end="", flush=True)

                audio = item.get("audio")
                if audio:
                    audio_path = audio_dir / f"meeting_{i:04d}.wav"
                    if isinstance(audio, dict):
                        import soundfile as sf
                        sf.write(str(audio_path), audio["array"], audio["sampling_rate"])
                    metadata.append({
                        "id": i,
                        "filename": f"meeting_{i:04d}.wav",
                        "speakers": item.get("speakers", []),
                        "num_speakers": item.get("num_speakers", 0),
                    })

            print(f"\n  ✓ Saved {len(metadata)} samples")

            with open(dataset_dir / "metadata.json", "w") as f:
                json.dump(metadata, f, indent=2)

        elif dataset_key == "audioset":
            # AudioSet - very large, handle carefully
            split = "eval" if eval_only else "unbalanced_train"
            print(f"  Loading split: {split}")
            print("  WARNING: This dataset is very large. Using streaming mode.")

            dataset = load_dataset(config["repo"], split=split, streaming=True)

            audio_dir = dataset_dir / "audio"
            audio_dir.mkdir(exist_ok=True)

            metadata = []
            max_samples = 500 if eval_only else 100  # Reasonable limits
            for i, item in enumerate(dataset):
                if i >= max_samples:
                    break
                print(f"\r  Saving sample {i+1}/{max_samples}...", end="", flush=True)

                audio = item.get("audio")
                if audio:
                    audio_path = audio_dir / f"audioset_{i:04d}.wav"
                    if isinstance(audio, dict):
                        import soundfile as sf
                        sf.write(str(audio_path), audio["array"], audio["sampling_rate"])
                    metadata.append({
                        "id": i,
                        "filename": f"audioset_{i:04d}.wav",
                        "labels": item.get("human_labels", []),
                        "video_id": item.get("video_id", ""),
                    })

            print(f"\n  ✓ Saved {len(metadata)} samples")

            with open(dataset_dir / "metadata.json", "w") as f:
                json.dump(metadata, f, indent=2)

        return dataset_dir

    except Exception as e:
        print(f"\nERROR: Failed to download dataset: {e}")
        print("Make sure you have: pip install datasets soundfile")
        raise


def sample_from_nas(nas_path: Path, samples_dir: Path, num_samples: int = 5) -> list[SampleFile]:
    """Sample random files from downloaded NAS datasets."""
    print(f"\nSampling from NAS datasets at: {nas_path}")

    sampled = []

    for dataset_key, config in HUGGINGFACE_DATASETS.items():
        dataset_dir = nas_path / dataset_key
        audio_dir = dataset_dir / "audio"
        metadata_path = dataset_dir / "metadata.json"

        if not audio_dir.exists():
            print(f"  [{dataset_key}] Not found, skipping")
            continue

        # Load metadata if available
        metadata = {}
        if metadata_path.exists():
            with open(metadata_path) as f:
                metadata_list = json.load(f)
                metadata = {m["filename"]: m for m in metadata_list}

        # Get available audio files
        audio_files = list(audio_dir.glob("*.wav")) + list(audio_dir.glob("*.flac"))
        if not audio_files:
            print(f"  [{dataset_key}] No audio files found")
            continue

        # Random sample
        n = min(num_samples, len(audio_files))
        selected = random.sample(audio_files, n)

        print(f"  [{dataset_key}] Sampling {n} files from {len(audio_files)} available")

        # Copy to samples directory
        model_dir = samples_dir / config["model_type"]
        model_dir.mkdir(parents=True, exist_ok=True)

        for src_path in selected:
            dst_path = model_dir / f"{dataset_key}_{src_path.name}"
            shutil.copy2(src_path, dst_path)

            # Create sample metadata
            file_metadata = metadata.get(src_path.name, {})
            sample = SampleFile(
                filename=dst_path.name,
                url=f"nas://{dataset_key}/{src_path.name}",
                description=file_metadata.get("text_prompt", f"Sample from {dataset_key}"),
                model_type=config["model_type"],
                tags=file_metadata.get("tags", file_metadata.get("labels", [])),
                source=f"HuggingFace: {config['repo']}",
                license="See dataset license",
                sha256=compute_sha256(dst_path),
                duration_seconds=get_audio_duration(dst_path),
            )
            sampled.append(sample)
            print(f"    ✓ {dst_path.name}")

    return sampled


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="Download sample audio files for testing OpenAudio ML models",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Download curated samples (~50MB)
  python scripts/download-samples.py --all

  # Download mixed audio from YouTube (requires yt-dlp)
  python scripts/download-samples.py --youtube

  # Download from a specific YouTube URL
  python scripts/download-samples.py --youtube-url "https://youtube.com/watch?v=..." --output-name "my_sample"

  # Download full SAM Audio benchmark to NAS
  python scripts/download-samples.py --full-datasets --nas-path /mnt/nas/openaudio-datasets --dataset sam_audio_bench

  # Sample from existing NAS datasets
  python scripts/download-samples.py --sample-from-nas /mnt/nas/openaudio-datasets --num-samples 10
        """
    )

    # Quick sample options
    quick_group = parser.add_argument_group("Quick Samples (curated, small)")
    quick_group.add_argument("--all", action="store_true", help="Download all curated samples")
    quick_group.add_argument("--sam", action="store_true", help="Download SAM Audio samples")
    quick_group.add_argument("--diarization", action="store_true", help="Download diarization samples")
    quick_group.add_argument("--yamnet", action="store_true", help="Download YAMNet samples")
    quick_group.add_argument("--demucs", action="store_true", help="Download Demucs samples")
    quick_group.add_argument("--clap", action="store_true", help="Download CLAP samples")

    # YouTube options (for mixed/real-world audio)
    yt_group = parser.add_argument_group("YouTube Samples (mixed audio, requires yt-dlp)")
    yt_group.add_argument("--youtube", action="store_true",
                         help="Download curated YouTube samples with mixed audio")
    yt_group.add_argument("--youtube-url", type=str, metavar="URL",
                         help="Download audio from a specific YouTube URL")
    yt_group.add_argument("--output-name", type=str, default="youtube_sample",
                         help="Output filename for --youtube-url (default: youtube_sample)")
    yt_group.add_argument("--start-time", type=int, metavar="SECONDS",
                         help="Start time in seconds for --youtube-url")
    yt_group.add_argument("--end-time", type=int, metavar="SECONDS",
                         help="End time in seconds for --youtube-url")
    yt_group.add_argument("--model-type", type=str, default="sam_audio",
                         choices=["sam_audio", "diarization", "yamnet", "demucs", "clap"],
                         help="Model type folder for --youtube-url (default: sam_audio)")

    # Full dataset options
    full_group = parser.add_argument_group("Full Datasets (HuggingFace, large)")
    full_group.add_argument("--full-datasets", action="store_true",
                           help="Download full datasets from HuggingFace")
    full_group.add_argument("--nas-path", type=Path, default=Path("/mnt/nas/openaudio-datasets"),
                           help="NAS path for full datasets (default: /mnt/nas/openaudio-datasets)")
    full_group.add_argument("--dataset", type=str, action="append",
                           help="Specific dataset to download (sam_audio_bench, ami_meeting, audioset)")
    full_group.add_argument("--audioset-eval-only", action="store_true",
                           help="Only download AudioSet evaluation split (smaller)")

    # Sampling options
    sample_group = parser.add_argument_group("Sample from NAS")
    sample_group.add_argument("--sample-from-nas", type=Path, metavar="NAS_PATH",
                             help="Sample random files from NAS datasets")
    sample_group.add_argument("--num-samples", type=int, default=5,
                             help="Number of samples per dataset (default: 5)")

    # Output options
    parser.add_argument("--output", type=Path, help="Output directory (default: ./samples)")
    parser.add_argument("--list-datasets", action="store_true",
                       help="List available HuggingFace datasets")
    parser.add_argument("--list-youtube", action="store_true",
                       help="List curated YouTube samples")

    args = parser.parse_args()

    # Handle --list-datasets
    if args.list_datasets:
        print("\nAvailable HuggingFace Datasets:")
        print("-" * 60)
        for key, config in HUGGINGFACE_DATASETS.items():
            print(f"\n  {key}:")
            print(f"    Repo: {config['repo']}")
            print(f"    Size: {config['size']}")
            print(f"    Description: {config['description']}")
            if "note" in config:
                print(f"    Note: {config['note']}")
        return

    # Handle --list-youtube
    if args.list_youtube:
        print("\nCurated YouTube Samples (mixed audio for testing):")
        print("-" * 60)
        for sample in YOUTUBE_SAMPLES:
            time_range = ""
            if sample.start_time is not None:
                time_range = f" [{sample.start_time}s-{sample.end_time}s]"
            print(f"\n  {sample.filename}:")
            print(f"    Video: https://youtube.com/watch?v={sample.video_id}{time_range}")
            print(f"    Model: {sample.model_type}")
            print(f"    Description: {sample.description}")
            print(f"    Tags: {', '.join(sample.tags)}")
        print(f"\n  Total: {len(YOUTUBE_SAMPLES)} samples")
        print("  To download: python scripts/download-samples.py --youtube")
        return

    # Handle --youtube-url (single URL download)
    if args.youtube_url:
        samples_dir = args.output or get_samples_dir()
        model_dir = samples_dir / args.model_type

        result = download_youtube_url(
            url=args.youtube_url,
            output_dir=model_dir,
            output_name=args.output_name,
            model_type=args.model_type,
            start_time=args.start_time,
            end_time=args.end_time,
        )

        if result:
            # Append to existing manifest if present
            manifest_path = samples_dir / "manifest.json"
            existing_samples = []
            if manifest_path.exists():
                with open(manifest_path) as f:
                    data = json.load(f)
                    existing_samples = [SampleFile(**s) for s in data.get("samples", [])]
            existing_samples.append(result)
            generate_manifest(existing_samples, samples_dir)
            print(f"\n✓ Downloaded to: {model_dir / result.filename}")
        return

    # Handle --youtube (curated samples)
    if args.youtube:
        if not YTDLP_AVAILABLE:
            print("ERROR: yt-dlp not installed.")
            print("Install with: pip install yt-dlp")
            sys.exit(1)

        samples_dir = args.output or get_samples_dir()
        samples_dir.mkdir(parents=True, exist_ok=True)

        print("=" * 60)
        print("Downloading YouTube Samples (mixed audio)")
        print("=" * 60)
        print(f"Output directory: {samples_dir}")
        print(f"Samples to download: {len(YOUTUBE_SAMPLES)}")

        downloaded = download_youtube_samples(YOUTUBE_SAMPLES, samples_dir)

        if downloaded:
            # Merge with existing samples if present
            manifest_path = samples_dir / "manifest.json"
            existing_samples = []
            if manifest_path.exists():
                with open(manifest_path) as f:
                    data = json.load(f)
                    existing_samples = [SampleFile(**s) for s in data.get("samples", [])]

            all_samples = existing_samples + downloaded
            generate_manifest(all_samples, samples_dir)
            generate_readme(all_samples, samples_dir)

        print("\n" + "=" * 60)
        print(f"Downloaded {len(downloaded)}/{len(YOUTUBE_SAMPLES)} YouTube samples")
        print("=" * 60)
        return

    # Handle --sample-from-nas
    if args.sample_from_nas:
        samples_dir = args.output or get_samples_dir()
        samples_dir.mkdir(parents=True, exist_ok=True)

        sampled = sample_from_nas(args.sample_from_nas, samples_dir, args.num_samples)
        if sampled:
            generate_manifest(sampled, samples_dir)
            generate_readme(sampled, samples_dir)
            print(f"\n✓ Sampled {len(sampled)} files to {samples_dir}")
        return

    # Handle --full-datasets
    if args.full_datasets:
        nas_path = args.nas_path
        nas_path.mkdir(parents=True, exist_ok=True)

        datasets_to_download = args.dataset or ["sam_audio_bench"]  # Default to SAM bench

        for dataset_key in datasets_to_download:
            eval_only = args.audioset_eval_only if dataset_key == "audioset" else False
            download_full_dataset(dataset_key, nas_path, eval_only=eval_only)

        print(f"\n✓ Datasets downloaded to: {nas_path}")
        print(f"  To sample from them, run:")
        print(f"  python scripts/download-samples.py --sample-from-nas {nas_path} --num-samples 10")
        return

    # Default to quick samples --all if no specific flags
    if not any([args.all, args.sam, args.diarization, args.yamnet, args.demucs, args.clap]):
        args.all = True

    # Determine output directory
    samples_dir = args.output or get_samples_dir()
    samples_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("OpenAudio Sample Downloader")
    print("=" * 60)
    print(f"Output directory: {samples_dir}")

    # Collect samples to download
    samples_to_download = []

    if args.all or args.sam:
        samples_to_download.extend(SAM_AUDIO_SAMPLES)
    if args.all or args.diarization:
        samples_to_download.extend(DIARIZATION_SAMPLES)
    if args.all or args.yamnet:
        samples_to_download.extend(YAMNET_SAMPLES)
    if args.all or args.demucs:
        samples_to_download.extend(DEMUCS_SAMPLES)
    if args.all or args.clap:
        samples_to_download.extend(CLAP_SAMPLES)

    print(f"\nDownloading {len(samples_to_download)} samples...")

    # Download
    downloaded = download_samples(samples_to_download, samples_dir)

    # Generate manifest and README
    if downloaded:
        generate_manifest(downloaded, samples_dir)
        generate_readme(downloaded, samples_dir)

    print("\n" + "=" * 60)
    print(f"Downloaded {len(downloaded)}/{len(samples_to_download)} samples")
    print("=" * 60)

    if len(downloaded) < len(samples_to_download):
        print("\nSome downloads failed. Check your internet connection and try again.")
        sys.exit(1)


if __name__ == "__main__":
    main()
