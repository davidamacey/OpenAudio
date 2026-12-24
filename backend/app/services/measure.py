"""A short stretch of a recording as WAV (the spectrogram's source) and its voice measurements."""

from __future__ import annotations

import io
from uuid import UUID

import soundfile as sf
from sqlalchemy.orm import Session

from app.analysis import voice
from app.core.errors import Invalid, TooLarge
from app.db.models import Recording
from app.schemas.understanding import MAX_EXCERPT_S, MAX_MEASURE_S, Formants, Measure, VoiceSummary
from app.services.recordings import get_row, require_ready
from app.sound import audio as media_audio
from app.storage.base import Storage

MEASURE_SR = 16000  # formants up to 5.5 kHz need at least 11 kHz


def _range(rec: Recording, start_s: float, end_s: float, limit_s: float) -> None:
    duration = rec.duration_s or 0.0
    if end_s <= start_s:
        raise Invalid("end_s must be after start_s")
    if start_s >= duration or end_s > duration + 0.05:
        raise Invalid(f"the range is outside the recording ({duration:.2f} s)")
    if end_s - start_s > limit_s:
        raise TooLarge(f"at most {limit_s:.0f} s at a time", code="range_too_long")


def excerpt_wav(
    db: Session, store: Storage, recording_id: UUID, start_s: float, end_s: float
) -> bytes:
    """16-bit WAV of [start_s, end_s) at the recording's own rate and channels, read by seeking in
    the canonical FLAC (at most MAX_EXCERPT_S, about 23 MB for stereo 48 kHz)."""
    rec = require_ready(get_row(db, recording_id))
    _range(rec, start_s, end_s, MAX_EXCERPT_S)
    assert rec.canonical_key is not None
    frames, sr = media_audio.read_frames(store.local_path(rec.canonical_key), start_s, end_s)
    buf = io.BytesIO()
    sf.write(buf, frames, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def measure(
    db: Session, store: Storage, recording_id: UUID, start_s: float, end_s: float
) -> Measure:
    rec = require_ready(get_row(db, recording_id))
    _range(rec, start_s, end_s, MAX_MEASURE_S)
    assert rec.canonical_key is not None
    audio = media_audio.read_mono(
        store.local_path(rec.canonical_key),
        MEASURE_SR,
        start_s,
        min(end_s, rec.duration_s or end_s),
    )
    result = voice.measure(audio, MEASURE_SR)
    summary = voice.summarize([result])
    return Measure(
        start_s=start_s,
        end_s=end_s,
        step_s=voice.STEP_S,
        pitch_hz=result.track.pitch_hz,
        formants_hz=Formants(f1=result.track.f1_hz, f2=result.track.f2_hz, f3=result.track.f3_hz),
        summary=VoiceSummary.model_validate(summary, from_attributes=True),
    )
