"""ffprobe and ffmpeg: probe audio and video containers, transcode to the canonical FLAC, measure
loudness.

Debian's ffmpeg is in every image. Every call has a timeout and raises MediaError with ffmpeg's own
message, which becomes the job's error text. Every file read is limited by `_input_limits`.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROBE_TIMEOUT_S = 60
# A 4 h file transcodes in a few minutes; the bound only stops a hung process.
TRANSCODE_TIMEOUT_S = 3600

# An upload is untrusted. FFmpeg's DASH and IMF demuxers and its SVG decoder (librsvg) hand XML to
# libxml2, and playlists (HLS, DASH, concat) open other files. So a file is read only as one of these
# containers, over only these protocols, and never by these decoders:
# https://ffmpeg.org/ffmpeg-formats.html#Format-Options (format_whitelist)
# https://ffmpeg.org/ffmpeg-protocols.html#Protocol-Options (protocol_whitelist)
# https://ffmpeg.org/ffmpeg-codecs.html#Codec-Options (codec_whitelist)
INPUT_DEMUXERS = (
    *("wav", "w64", "aiff", "au", "caf", "flac", "mp3", "aac", "ac3", "eac3", "amr", "ape", "wv"),
    *("ogg", "matroska", "mov", "mpeg", "mpegts", "avi", "asf", "flv"),  # matroska: webm; mov: mp4
)
INPUT_PROTOCOLS = ("file",)
XML_DECODERS = ("librsvg",)


EMPTY = "the file has no audio in it: its length is 0 s"


class MediaError(RuntimeError):
    """A file ffmpeg cannot read or write; the message is safe to show."""


@dataclass(frozen=True)
class Probe:
    container: str
    codec: str
    duration_s: float | None
    sample_rate: int
    channels: int
    creation_time: str | None


def _run(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"{args[0]} took longer than {timeout:.0f} s") from exc


def _last_line(stderr: str) -> str:
    lines = [ln.strip() for ln in stderr.splitlines() if ln.strip()]
    return lines[-1] if lines else "unknown error"


@lru_cache(maxsize=1)
def _allowed_decoders() -> str:
    """This ffmpeg's decoders without `XML_DECODERS`, comma separated. All the others, not only the
    audio ones: ffprobe exits 1 when the decoder of any stream (video, cover art, subtitles) is not
    allowed."""
    args = ["ffmpeg", "-v", "error", "-hide_banner", "-decoders"]
    try:
        # Not `_run`: tests replace that to record the calls that read a file.
        proc = subprocess.run(
            args, capture_output=True, text=True, timeout=PROBE_TIMEOUT_S, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError(f"ffmpeg took longer than {PROBE_TIMEOUT_S} s") from exc
    # A legend, a line of dashes, then one "flags name description" line per decoder.
    table = proc.stdout.partition("------")[2]
    names = [fields[1] for line in table.splitlines() if len(fields := line.split()) > 1]
    if proc.returncode != 0 or not names:
        raise MediaError("ffmpeg listed no decoders")
    return ",".join(name for name in names if name not in XML_DECODERS)


def _input_limits() -> list[str]:
    """The options of ffprobe and ffmpeg that bound how the file after them is read."""
    return [
        "-protocol_whitelist",
        ",".join(INPUT_PROTOCOLS),
        "-format_whitelist",
        ",".join(INPUT_DEMUXERS),
        "-codec_whitelist",
        _allowed_decoders(),
    ]


def _input(path: Path) -> list[str]:
    """ffmpeg's arguments for reading `path`: audio only, within the limits."""
    return ["-vn", "-sn", "-dn", *_input_limits(), "-i", str(path)]


def probe(path: Path) -> Probe:
    """Container, first audio stream and duration of an audio or video file."""
    proc = _run(
        [
            "ffprobe",
            "-v",
            "error",
            *_input_limits(),
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        PROBE_TIMEOUT_S,
    )
    if proc.returncode != 0:
        raise MediaError(f"not a readable media file: {_last_line(proc.stderr)}")
    data = json.loads(proc.stdout or "{}")
    audio = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
    if not audio:
        raise MediaError("the file has no audio stream")
    stream = audio[0]
    fmt = data.get("format", {})
    duration = stream.get("duration") or fmt.get("duration")
    tags = {**fmt.get("tags", {}), **stream.get("tags", {})}
    return Probe(
        container=str(fmt.get("format_name", "unknown")),
        codec=str(stream.get("codec_name", "unknown")),
        duration_s=float(duration) if duration not in (None, "N/A") else None,
        sample_rate=int(stream.get("sample_rate") or 0),
        channels=int(stream.get("channels") or 0),
        creation_time=tags.get("creation_time"),
    )


def to_flac(src: Path, dest: Path, *, limit_s: float) -> None:
    """Decode the first audio stream (of an audio or video file) to FLAC at its own rate.

    Writing stops one second past `limit_s` (ffmpeg's `-t`, https://ffmpeg.org/ffmpeg.html), so a
    file whose header understates or hides its length cannot fill the disk, and one longer than the
    limit is still longer than it after the decode, which the caller checks.
    """
    proc = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-y",
            *_input(src),
            "-map",
            "0:a:0",
            "-vn",
            "-t",
            str(limit_s + 1),
            "-c:a",
            "flac",
            "-compression_level",
            "5",
            str(dest),
        ],
        TRANSCODE_TIMEOUT_S,
    )
    if proc.returncode != 0 or not dest.is_file():
        raise MediaError(f"could not decode the audio: {_last_line(proc.stderr)}")


def encode(src: Path, dest: Path, fmt: str, sample_rate: int | None = None) -> None:
    """Encode a FLAC or WAV file to wav, flac or mp3 (LAME VBR ~190 kb/s)."""
    codec = {
        "wav": ["-c:a", "pcm_s16le"],
        "flac": ["-c:a", "flac"],
        "mp3": ["-c:a", "libmp3lame", "-q:a", "2"],
    }[fmt]
    rate = ["-ar", str(sample_rate)] if sample_rate else []
    proc = _run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", *_input(src), *codec, *rate, str(dest)],
        TRANSCODE_TIMEOUT_S,
    )
    if proc.returncode != 0 or not dest.is_file():
        raise MediaError(f"could not encode {fmt}: {_last_line(proc.stderr)}")


@dataclass(frozen=True)
class Loudness:
    integrated_lufs: float | None
    range_lu: float | None
    true_peak_dbtp: float | None


_SUMMARY_FLOAT = r"(-?\d+(?:\.\d+)?|-inf)"


def _summary_value(summary: str, label: str) -> float | None:
    match = re.search(rf"{label}:\s+{_SUMMARY_FLOAT}", summary)
    if match is None or match.group(1) == "-inf":
        return None
    return float(match.group(1))


def loudness(path: Path) -> Loudness:
    """ITU-R BS.1770 integrated loudness, loudness range and true peak from ffmpeg's ebur128."""
    proc = _run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-nostats",
            *_input(path),
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        TRANSCODE_TIMEOUT_S,
    )
    if proc.returncode != 0:
        raise MediaError(f"loudness measurement failed: {_last_line(proc.stderr)}")
    return parse_ebur128_summary(proc.stderr)


def parse_ebur128_summary(stderr: str) -> Loudness:
    idx = stderr.rfind("Summary:")
    if idx < 0:
        raise MediaError("ffmpeg ebur128 printed no summary")
    summary = stderr[idx:]
    return Loudness(
        integrated_lufs=_summary_value(summary, "I"),
        range_lu=_summary_value(summary, "LRA"),
        true_peak_dbtp=_summary_value(summary, "Peak"),
    )
