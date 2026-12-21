#!/usr/bin/env python3
"""Download the audio samples the end-to-end checks use.

Every source is pinned by URL and sha256 and carries its licence; the folder gets a ``manifest.json`` that
records both. Compressed sources are decoded to WAV with ffmpeg. Runs in the backend container
(``./openaudio.sh samples``), which has httpx and ffmpeg.

Usage: download-samples.py [--output DIR] [--list]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

USER_AGENT = "OpenAudio-sample-downloader/1.0"
TIMEOUT_S = 60
MAX_BYTES = 20 * 1024 * 1024

_WHISPER = (
    "https://raw.githubusercontent.com/openai/whisper/86098128c0b4f24f0e2aa2994de830614b474227"
)
_PYANNOTE = (
    "https://raw.githubusercontent.com/pyannote/pyannote-audio/"
    "ea18bc70d8b8546bda5733b2218d3b4c16998d1e/src/pyannote/audio/sample"
)
_PDX = (
    "https://raw.githubusercontent.com/pdx-cs-sound/wavs/ed5ebcbbbc2d11f0adddc9b50b78d581c29f738c"
)
_COMMONS = "https://upload.wikimedia.org/wikipedia/commons"
_KOKORO = "https://huggingface.co/hexgrad/Kokoro-82M/resolve/f3ff3571791e39611d31c381e3a41a3af07b4987/samples"
_VOXLINGUA = (
    "https://huggingface.co/speechbrain/lang-id-voxlingua107-ecapa/resolve/"
    "0253049ae131d6a4be1c4f0d8b0ff483a0f8c8e9"
)


@dataclass(frozen=True)
class Sample:
    path: str
    url: str
    sha256: str
    licence: str
    description: str
    transcript: str = ""


SAMPLES = (
    Sample(
        "diarization/english_speech.wav",
        f"{_WHISPER}/tests/jfk.flac",
        "63a4b1e4c1dc655ac70961ffbf518acd249df237e5a0152faae9a4a836949715",
        "Public domain speech (J. F. Kennedy, 1961); file from openai/whisper (MIT)",
        "One English speaker, with a reference transcript",
        "And so, my fellow Americans, ask not what your country can do for you, "
        "ask what you can do for your country.",
    ),
    Sample(
        "diarization/two_speakers.wav",
        f"{_PYANNOTE}/sample.wav",
        "c319b4abca767b124e41432d364fd7df006cb26bb79d09326c487d606a134e6e",
        "Sample shipped with pyannote.audio (MIT)",
        "Two speakers in conversation, 30 s",
    ),
    Sample(
        "diarization/two_speakers.rttm",
        f"{_PYANNOTE}/sample.rttm",
        "d78fe62c69d8e6dcbb42c26adfce83faccb374c5a1e6d987fe37f85f1c173c87",
        "Sample shipped with pyannote.audio (MIT)",
        "Reference speaker turns of two_speakers.wav",
    ),
    Sample(
        "diarization/german_speech.wav",
        "https://models.silero.ai/vad_models/de.wav",
        "ce66587c65c2a0d6bb63f0dd43837954b57bdc5a32f90f62ef3ebdca120966dd",
        "Test audio published by snakers4/silero-vad; no licence stated",
        "German speech",
    ),
    Sample(
        "diarization/spanish_speech.wav",
        "https://models.silero.ai/vad_models/es.wav",
        "625e0d6d5c422129755f576b8e6dcba9270b7032b1de4361294f9bc91895f404",
        "Test audio published by snakers4/silero-vad; no licence stated",
        "Spanish speech",
    ),
    Sample(
        "diarization/chinese_speech.wav",
        f"{_COMMONS}/a/a5/Zh%2C_cmn%2C_bjjg%2C_%E7%BB%B4%E5%9F%BA%E7%99%BE%E7%A7%91%2C_"
        "%E8%87%AA%E7%94%B1%E7%9A%84%E7%99%BE%E7%A7%91%E5%85%A8%E4%B9%A6.oga",
        "dce20db102bbadb495877e6730b4f594a55cd3d0725b9747c46354ef8ef2a4a5",
        "CC0 (Wikimedia Commons)",
        "Mandarin, a language Parakeet does not cover",
        "维基百科\uff0c自由的百科全书",
    ),
    Sample(
        "yamnet/cat_meow.wav",
        "https://storage.googleapis.com/audioset/miaow_16k.wav",
        "f2a00c3a3e7596f1541c4cbd59d6034a674b76ae9c53c8784882345c044da558",
        "TensorFlow Hub YAMNet example audio; no licence stated",
        "A cat meowing",
    ),
    Sample(
        "sam_audio/car_horn.wav",
        f"{_PDX}/car-horn.wav",
        "3a3a52fce4e11f1bece7c7b0bcfce3d297e33d14b00b02de207ae2693253e57e",
        "CC0 (pdx-cs-sound/wavs)",
        "A car horn",
    ),
    Sample(
        "sam_audio/coffee_shop_ambience.wav",
        f"{_COMMONS}/b/b5/Restaurant_ambience.ogg",
        "0aeb1fa7a3d9647d3284e97d9880b6375b54db2eda6a517c64e3bb02ac8a51cc",
        "Public domain (Wikimedia Commons)",
        "Background noise of a restaurant, used as the noise to remove",
    ),
    Sample(
        "language/udhr_th.wav",
        f"{_VOXLINGUA}/udhr_th.wav",
        "5bdc3a0a686eed58c6ccff264c5605a3c245e6598610dcc6e355104758acc6d7",
        "Test audio in speechbrain/lang-id-voxlingua107-ecapa (Apache-2.0 repository)",
        "Thai speech, a language Parakeet does not cover",
    ),
    Sample(
        "synthetic/kokoro_speech.wav",
        f"{_KOKORO}/af_heart_3.wav",
        "e758efcd852e77569772ee5a424df724695903db61a323a6021ee1c6a50ca616",
        "Sample audio in hexgrad/Kokoro-82M (Apache-2.0 repository)",
        "English from a text-to-speech model (Kokoro), for the synthetic-voice hint",
    ),
)


class DownloadError(Exception):
    pass


def fetch(client: httpx.Client, url: str, dest: Path, sha256: str) -> None:
    """Download ``url`` to ``dest`` through a ``.part`` file, keeping it only if the hash matches."""
    part = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    size = 0
    try:
        with client.stream("GET", url) as response, part.open("wb") as out:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise DownloadError(f"{url}: more than {MAX_BYTES} bytes")
                digest.update(chunk)
                out.write(chunk)
        if digest.hexdigest() != sha256:
            raise DownloadError(f"{url}: sha256 {digest.hexdigest()} is not the pinned {sha256}")
        part.replace(dest)
    except (httpx.HTTPError, OSError) as error:
        raise DownloadError(f"{url}: {error}") from error
    finally:
        part.unlink(missing_ok=True)


def to_wav(source: Path, dest: Path) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise DownloadError("ffmpeg is needed to decode compressed samples")
    result = subprocess.run(
        [ffmpeg, "-v", "error", "-y", "-i", str(source), "-acodec", "pcm_s16le", str(dest)],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
        check=False,
    )
    if result.returncode != 0:
        raise DownloadError(f"ffmpeg could not decode {source.name}: {result.stderr.strip()}")


def install(client: httpx.Client, sample: Sample, root: Path, recorded: dict[str, str]) -> None:
    dest = root / sample.path
    if dest.is_file() and recorded.get(sample.path) == sample.sha256:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    source_suffix = Path(sample.url).suffix
    if source_suffix == dest.suffix:
        fetch(client, sample.url, dest, sample.sha256)
        return
    source = dest.with_name(dest.stem + ".source" + source_suffix)
    try:
        fetch(client, sample.url, source, sample.sha256)
        to_wav(source, dest)
    finally:
        source.unlink(missing_ok=True)


def download_all(
    client: httpx.Client, root: Path, samples: tuple[Sample, ...] = SAMPLES
) -> list[str]:
    """Install every sample under ``root`` and return the error messages of those that failed."""
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "manifest.json"
    recorded: dict[str, str] = {}
    if manifest.is_file():
        data = json.loads(manifest.read_text(encoding="utf-8"))
        recorded = {e["path"]: e["sha256"] for e in data.get("samples", []) if "path" in e}
    done: list[dict[str, str]] = []
    errors: list[str] = []
    for sample in samples:
        try:
            install(client, sample, root, recorded)
        except DownloadError as error:
            errors.append(str(error))
            continue
        done.append(asdict(sample))
    manifest.write_text(
        json.dumps({"samples": done}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=Path(__file__).parent.parent / "samples")
    parser.add_argument("--list", action="store_true", help="print the samples and their licences")
    args = parser.parse_args(argv)
    if args.list:
        for sample in SAMPLES:
            sys.stdout.write(f"{sample.path}: {sample.description} [{sample.licence}]\n")
        return 0
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=TIMEOUT_S) as client:
        errors = download_all(client, args.output)
    for message in errors:
        sys.stderr.write(f"ERROR: {message}\n")
    sys.stdout.write(f"{len(SAMPLES) - len(errors)} of {len(SAMPLES)} samples in {args.output}\n")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
