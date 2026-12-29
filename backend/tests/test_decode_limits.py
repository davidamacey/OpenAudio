"""No decode of a user's file runs past its length limit, whatever the file's header says, and an
upload is spooled beside the media rather than on the container's root disk."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import numpy as np
import pytest
import soundfile as sf

from app.core.config import get_settings
from app.schemas.understanding import MAX_CLIP_S
from app.sound import ffmpeg
from app.workers.context import JobContext, JobFailed
from app.workers.handlers import fingerprints
from app.workers.handlers import ingest as ingest_handler

FFMPEG = shutil.which("ffmpeg")
RATE = 8000


def _flac(path: Path, seconds: float, *, header_seconds: float) -> Path:
    """A tone whose STREAMINFO states `header_seconds` (0: unknown) whatever it really holds.
    https://www.rfc-editor.org/rfc/rfc9639.html#name-streaminfo"""
    assert FFMPEG is not None, "ffmpeg must be on PATH (it is in every image)"
    tone = f"sine=frequency=440:sample_rate={RATE}:duration={seconds}"
    subprocess.run(
        [FFMPEG, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", tone, str(path)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    data = bytearray(path.read_bytes())
    # The total sample count is the low 36 bits of the 8 bytes at offset 18.
    field = int.from_bytes(data[18:26], "big") >> 36 << 36
    data[18:26] = (field | int(header_seconds * RATE)).to_bytes(8, "big")
    path.write_bytes(bytes(data))
    return path


def _seconds(path: Path) -> float:
    info = sf.info(path)
    return float(info.frames / info.samplerate)


def _ctx(scratch: Path, source: Path, **settings: Any) -> JobContext:
    return cast(
        JobContext,
        SimpleNamespace(
            scratch=scratch,
            settings=get_settings().model_copy(update=settings),
            store=SimpleNamespace(local_path=lambda _key: source),
            progress=lambda *_a, **_kw: None,
        ),
    )


def test_the_decode_stops_one_second_past_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str]] = []

    def run(args: list[str], _timeout: float) -> subprocess.CompletedProcess[str]:
        seen.append(args)
        Path(args[-1]).touch()
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(ffmpeg, "_run", run)
    ffmpeg.to_flac(tmp_path / "in.opus", tmp_path / "out.flac", limit_s=14400)
    args = seen[0]
    # An output option: it bounds what is written.
    assert args.index("-t") > args.index("-i")
    assert float(args[args.index("-t") + 1]) == 14401


@pytest.mark.parametrize("header_seconds", [0, 1], ids=["length unknown", "length understated"])
def test_ingest_refuses_a_file_that_hides_its_length_without_decoding_it_all(
    tmp_path: Path, header_seconds: int
) -> None:
    source = _flac(tmp_path / "long.flac", 30, header_seconds=header_seconds)
    assert ffmpeg.probe(source).duration_s == (header_seconds or None)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    ctx = _ctx(scratch, source, max_audio_seconds=2)
    with pytest.raises(JobFailed, match=r"longer than MAX_AUDIO_SECONDS \(2 s\)"):
        ingest_handler.ingest_file(ctx, 1, source)
    assert _seconds(scratch / "canonical.flac") == pytest.approx(3.0, abs=0.1)


def test_a_file_without_any_audio_is_not_called_too_long(tmp_path: Path) -> None:
    source = tmp_path / "empty.wav"
    sf.write(source, np.zeros(0, np.float32), RATE)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    with pytest.raises(JobFailed, match="no audio in it: its length is 0 s"):
        ingest_handler.ingest_file(_ctx(scratch, source), 1, source)
    with pytest.raises(JobFailed, match="no audio in it: its length is 0 s"):
        fingerprints.uploaded_clip(_ctx(scratch, source), "clips/x.wav")


def test_an_uploaded_clip_that_understates_its_length_is_refused(tmp_path: Path) -> None:
    source = _flac(tmp_path / "clip.flac", MAX_CLIP_S + 30, header_seconds=1)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    with pytest.raises(JobFailed, match="a clip is at most"):
        fingerprints.uploaded_clip(_ctx(scratch, source), "clips/x.flac")
    assert _seconds(scratch / "clip.flac") <= MAX_CLIP_S + 1.1


def test_an_uploaded_clip_within_the_limit_is_decoded_for_the_search(tmp_path: Path) -> None:
    source = _flac(tmp_path / "clip.flac", 5, header_seconds=5)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    clip, duration = fingerprints.uploaded_clip(_ctx(scratch, source), "clips/x.flac")
    assert clip.parent == scratch and duration == pytest.approx(5.0, abs=0.1)


async def _spooled_under(scratch: Path) -> str:
    from app import main

    async with main.lifespan(main.app):
        with tempfile.SpooledTemporaryFile(max_size=1) as spool:  # what Starlette spools into
            spool.write(b"past max_size, so it rolls over to disk")
            return os.readlink(f"/proc/self/fd/{spool.fileno()}")


def test_uploads_spool_into_scratch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import anyio

    from app import main

    scratch = tmp_path / "scratch"
    monkeypatch.setattr(tempfile, "tempdir", None)
    monkeypatch.setattr(
        main, "settings", get_settings().model_copy(update={"scratch_dir": scratch})
    )
    monkeypatch.setattr(main, "upgrade_to_head", lambda: None)
    assert anyio.run(_spooled_under, scratch).startswith(f"{scratch}/")
