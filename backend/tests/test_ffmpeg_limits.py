"""An upload is untrusted: every ffmpeg and ffprobe call that reads a file is limited to audio and video
containers, the `file` protocol and decoders that are not built on libxml2 (app.sound.ffmpeg).

Uses ffmpeg from PATH (in every image) on files generated in the test.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

from app.sound import audio, ffmpeg

FFMPEG = shutil.which("ffmpeg")
TONE = ("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2")
PICTURE = ("-f", "lavfi", "-i", "testsrc=size=64x64:rate=1:duration=1")


def _make(path: Path, *args: str) -> Path:
    assert FFMPEG is not None, "ffmpeg must be on PATH (it is in every image)"
    subprocess.run(
        [FFMPEG, "-nostdin", "-v", "error", "-y", *args, str(path)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return path


Call = Callable[[Path, Path], object]
CALLS: dict[str, Call] = {
    "probe": lambda src, _dest: ffmpeg.probe(src),
    "to_flac": lambda src, dest: ffmpeg.to_flac(src, dest, limit_s=60),
    "encode": lambda src, dest: ffmpeg.encode(src, dest, "wav"),
    "loudness": lambda src, _dest: ffmpeg.loudness(src),
}


@pytest.mark.parametrize("call", sorted(CALLS))
def test_every_read_of_a_file_is_limited(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    seen: list[list[str]] = []

    def run(args: list[str], _timeout: float) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        (tmp_path / "out").touch()
        stdout = '{"streams": [{"codec_type": "audio"}]}'
        return subprocess.CompletedProcess(args, 0, stdout, "Summary:")

    monkeypatch.setattr(ffmpeg, "_run", run)
    source = tmp_path / "in.bin"
    CALLS[call](source, tmp_path / "out")
    args = seen[0]
    # Input options: they bind only when they come before the file they are for.
    before = args[: args.index(str(source))]

    def value(option: str) -> list[str]:
        return before[before.index(option) + 1].split(",")

    assert value("-protocol_whitelist") == ["file"]
    demuxers = set(value("-format_whitelist"))
    assert {"wav", "flac", "mp3", "ogg", "matroska", "mov", "mpegts"} <= demuxers
    assert not demuxers & {"dash", "hls", "imf", "concat", "tee", "image2", "svg_pipe"}
    decoders = set(value("-codec_whitelist"))
    assert {"flac", "aac", "pcm_s16le"} <= decoders
    assert "librsvg" not in decoders
    if args[0] == "ffmpeg":
        assert {"-vn", "-sn", "-dn"} <= set(before)


# What each file would do without the limits: the first three open the other files they name.
_MPD = """<?xml version="1.0"?>
<!DOCTYPE MPD [<!ENTITY a "x">]>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static" mediaPresentationDuration="PT2S"
     profiles="urn:mpeg:dash:profile:isoff-on-demand:2011"><Period><AdaptationSet contentType="audio">
<Representation id="1" bandwidth="1"><BaseURL>{private}</BaseURL></Representation>
</AdaptationSet></Period></MPD>
"""
_M3U8 = "#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\n{private}\n#EXT-X-ENDLIST\n"
_FFCONCAT = "ffconcat version 1.0\nfile {name}\n"
_SVG = """<?xml version="1.0"?>
<!DOCTYPE svg [<!ENTITY a "x">]>
<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"/>
"""
HOSTILE = {
    "dash manifest": ("upload.mpd", _MPD, "private.m4a"),
    "hls playlist": ("upload.m3u8", _M3U8, "private.ts"),
    "concat script": ("upload.txt", _FFCONCAT, "private.wav"),
    "svg picture": ("upload.svg", _SVG, "private.wav"),
    "dash manifest named as audio": ("upload.mp3", _MPD, "private.m4a"),
}


@pytest.mark.parametrize("case", sorted(HOSTILE))
def test_a_manifest_or_picture_is_refused_as_not_audio(tmp_path: Path, case: str) -> None:
    name, body, private_name = HOSTILE[case]
    private = _make(tmp_path / private_name, *TONE)
    upload = tmp_path / name
    upload.write_text(body.format(private=private, name=private.name), encoding="utf-8")
    with pytest.raises(ffmpeg.MediaError, match="not a readable media file"):
        ffmpeg.probe(upload)
    with pytest.raises(ffmpeg.MediaError, match="could not decode"):
        ffmpeg.to_flac(upload, tmp_path / "out.flac", limit_s=60)
    assert not (tmp_path / "out.flac").exists()


# Each extra input is one stream ffprobe opens a decoder for, though only the audio is kept.
EXTRAS = {
    "cover art in mp3": ("cover.mp3", ("-c:a", "libmp3lame", "-c:v", "png")),
    "cover art in flac": ("cover.flac", ("-c:a", "flac", "-c:v", "png")),
    "video in mpeg-ts": ("clip.ts", ("-c:a", "aac", "-c:v", "mpeg2video")),
    "video in avi": ("clip.avi", ("-c:a", "libmp3lame", "-c:v", "mpeg4")),
}


@pytest.mark.parametrize("case", sorted(EXTRAS))
def test_pictures_and_video_beside_the_audio_are_accepted(tmp_path: Path, case: str) -> None:
    name, codecs = EXTRAS[case]
    if case.startswith("cover"):
        picture = ("-i", str(_make(tmp_path / "art.png", *PICTURE, "-frames:v", "1")))
        codecs = (*codecs, "-disposition:v", "attached_pic")
    else:
        picture = PICTURE
    source = _make(tmp_path / name, *TONE, *picture, "-map", "0", "-map", "1", *codecs)
    assert ffmpeg.probe(source).sample_rate == 44100
    ffmpeg.to_flac(source, tmp_path / "out.flac", limit_s=60)
    sr, _channels, frames = audio.info(tmp_path / "out.flac")
    assert frames / sr == pytest.approx(2.0, abs=0.1)


def test_subtitles_beside_the_audio_are_accepted(tmp_path: Path) -> None:
    srt = tmp_path / "words.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
    source = _make(tmp_path / "subtitled.mkv", *TONE, "-i", str(srt), "-c:a", "flac")
    assert ffmpeg.probe(source).codec == "flac"
