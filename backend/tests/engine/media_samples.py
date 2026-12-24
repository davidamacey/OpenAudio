"""Files as the engine sends them: whole FLAC files, cut into the messages of a call."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Iterator

import numpy as np
import soundfile as sf

from app.engine._gen import engine_pb2 as pb

TARGET, RESIDUAL = pb.AUDIO_PART_TARGET, pb.AUDIO_PART_RESIDUAL
SAM = pb.AnalysisModel(
    id="sam-audio-small",
    revision="r7",
    license="SAM-License",
    licence_use="custom-terms",
    device="cuda",
    precision="bf16",
)
DENOISER = pb.AnalysisModel(
    id="dpdfnet", revision="r2", license="Apache-2.0", licence_use="any", device="cpu"
)


def flac(level: float = 0.2, seconds: float = 0.5, rate: int = 16000) -> bytes:
    out = io.BytesIO()
    tone = level * np.sin(np.arange(int(seconds * rate)) * 0.3)
    sf.write(out, tone.astype(np.float32), rate, format="FLAC")
    return out.getvalue()


def separated(part: int, data: bytes, pieces: int = 3) -> list[pb.SeparateResponse]:
    """One file in `pieces` messages, its totals with the last."""
    size = -(-len(data) // pieces)
    messages = [
        pb.SeparateResponse(part=part, data=data[i : i + size]) for i in range(0, len(data), size)
    ]
    end = messages[-1]
    end.last, end.bytes, end.sha256 = True, len(data), hashlib.sha256(data).hexdigest()
    end.extension, end.content_type, end.sample_rate_hz = "flac", "audio/flac", 16000
    end.seed, end.preset, end.watermark = 2**63 + 5, "fast", "a1b2"
    end.model.CopyFrom(SAM)
    return messages


def cleaned(data: bytes) -> Iterator[pb.DenoiseResponse]:
    yield pb.DenoiseResponse(fraction=0.5)
    half = len(data) // 2
    yield pb.DenoiseResponse(data=data[:half])
    yield pb.DenoiseResponse(
        data=data[half:],
        last=True,
        bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        extension="flac",
        content_type="audio/flac",
        sample_rate_hz=16000,
        model=DENOISER,
    )
