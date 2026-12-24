"""SQL for how loud a recording is: one row per recording, written once, because its audio never changes."""

from __future__ import annotations

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import RecordingLoudness


def is_known(db: Session, recording_id: int) -> bool:
    """pk_recording_loudness (recording_id)."""
    return bool(db.scalar(select(exists().where(RecordingLoudness.recording_id == recording_id))))


def add(
    db: Session,
    recording_id: int,
    *,
    integrated_lufs: float | None,
    true_peak_dbtp: float | None,
    peaks_dbtp: bytes,
) -> None:
    """pk_recording_loudness (recording_id). The row of a job that was faster stays: it says the same."""
    db.execute(
        insert(RecordingLoudness)
        .values(
            recording_id=recording_id,
            integrated_lufs=integrated_lufs,
            true_peak_dbtp=true_peak_dbtp,
            peaks_dbtp=peaks_dbtp,
        )
        .on_conflict_do_nothing()
    )
