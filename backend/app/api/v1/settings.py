"""
Settings API Endpoints

GET / PUT for application-wide settings.
Settings are persisted in the database and fall back to environment variables.
"""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.settings import AppSettings, SettingsUpdate
from app.services.settings_service import SettingsService

router = APIRouter()


def _flatten_update(data: SettingsUpdate) -> dict[str, Any]:
    """Convert the nested SettingsUpdate into flat DB keys."""
    flat: dict[str, Any] = {}

    if data.analysis_models is not None:
        am = data.analysis_models
        flat["diarization.enabled"] = am.diarization.enabled
        flat["diarization.min_speakers"] = am.diarization.min_speakers
        flat["diarization.max_speakers"] = am.diarization.max_speakers
        flat["event_detection.enabled"] = am.event_detection.enabled
        flat["event_detection.model"] = am.event_detection.model
        flat["event_detection.confidence_threshold"] = (
            am.event_detection.confidence_threshold
        )
        flat["emotion_detection.enabled"] = am.emotion_detection.enabled
        flat["emotion_detection.use_diarization"] = am.emotion_detection.use_diarization
        flat["vad.enabled"] = am.vad.enabled
        flat["vad.threshold"] = am.vad.threshold
        flat["separation.enabled"] = am.separation.enabled
        flat["separation.model"] = am.separation.model
        flat["separation.sam_model_size"] = am.separation.sam_model_size
        flat["separation.chunk_duration"] = am.separation.chunk_duration
        flat["enhancement.enabled"] = am.enhancement.enabled
        flat["enhancement.noise_reduction"] = am.enhancement.noise_reduction

    if data.audio_processing is not None:
        ap = data.audio_processing
        flat["audio.sample_rate"] = ap.sample_rate
        flat["audio.channels"] = ap.channels
        flat["audio.chunk_duration"] = ap.chunk_duration

    if data.export is not None:
        ex = data.export
        flat["export.format"] = ex.format
        flat["export.sample_rate"] = ex.sample_rate
        flat["export.bit_depth"] = ex.bit_depth

    if data.gpu is not None:
        g = data.gpu
        flat["gpu.use_fp16"] = g.use_fp16
        flat["gpu.use_bf16"] = g.use_bf16
        flat["gpu.memory_fraction"] = g.gpu_memory_fraction

    if data.analysis_toggles is not None:
        at = data.analysis_toggles
        flat["analysis.enable_bpm"] = at.enable_bpm
        flat["analysis.enable_key"] = at.enable_key
        flat["analysis.enable_loudness"] = at.enable_loudness

    return flat


@router.get("/", response_model=AppSettings)
async def get_settings(db: Session = Depends(get_db)) -> AppSettings:
    """Return all application settings (DB values merged with env defaults)."""
    return SettingsService(db).get_settings()


@router.put("/", response_model=AppSettings)
async def update_settings(
    body: SettingsUpdate,
    db: Session = Depends(get_db),
) -> AppSettings:
    """Update application settings. Only provided sections are persisted."""
    flat = _flatten_update(body)
    return SettingsService(db).update_settings(flat)
