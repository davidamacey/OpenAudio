"""
Settings Service

Manages system settings with a three-layer hierarchy:
  1. Code defaults (Pydantic schema defaults)
  2. Environment variable overrides (config.py)
  3. Database overrides (system_settings table)

The database layer wins when present, then env vars, then code defaults.
"""

import logging
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import settings as env_settings
from app.db.models.system_setting import SystemSetting
from app.schemas.settings import (
    AnalysisModelSettings,
    AnalysisToggles,
    AppSettings,
    AudioProcessingSettings,
    EmotionDetectionSettings,
    ExportSettings,
    GpuSettings,
    VadSettings,
)

logger = logging.getLogger(__name__)

# Maps DB key -> (env_var_attr on Settings, python type for casting).
# Empty string means no env-var backing (use schema default only).
_SETTINGS_MAP: dict[str, tuple[str, type]] = {
    "diarization.enabled": ("", bool),
    "diarization.min_speakers": ("DIARIZATION_MIN_SPEAKERS", int),
    "diarization.max_speakers": ("DIARIZATION_MAX_SPEAKERS", int),
    "event_detection.enabled": ("", bool),
    "event_detection.model": ("", str),
    "event_detection.confidence_threshold": ("YAMNET_CONFIDENCE_THRESHOLD", float),
    "emotion_detection.enabled": ("", bool),
    "emotion_detection.use_diarization": ("", bool),
    "vad.enabled": ("", bool),
    "vad.threshold": ("SILERO_VAD_THRESHOLD", float),
    "separation.enabled": ("", bool),
    "separation.model": ("", str),
    "separation.sam_model_size": ("", str),
    "separation.chunk_duration": ("", int),
    "enhancement.enabled": ("", bool),
    "enhancement.noise_reduction": ("", float),
    "audio.sample_rate": ("AUDIO_SAMPLE_RATE", int),
    "audio.channels": ("AUDIO_CHANNELS", int),
    "audio.chunk_duration": ("CHUNK_DURATION_SECONDS", int),
    "export.format": ("EXPORT_FORMAT_DEFAULT", str),
    "export.sample_rate": ("EXPORT_SAMPLE_RATE_DEFAULT", int),
    "export.bit_depth": ("EXPORT_BIT_DEPTH_DEFAULT", int),
    "gpu.use_fp16": ("USE_FP16", bool),
    "gpu.use_bf16": ("USE_BF16", bool),
    "gpu.memory_fraction": ("GPU_MEMORY_FRACTION", float),
    "analysis.enable_bpm": ("", bool),
    "analysis.enable_key": ("", bool),
    "analysis.enable_loudness": ("", bool),
}


def _cast(raw: str, target_type: type) -> Any:
    """Convert a string DB value to the expected Python type."""
    if target_type is bool:
        return raw.lower() in ("true", "1", "yes")
    return target_type(raw)


class SettingsService:
    """Read / write application settings (DB-backed with env-var fallback)."""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_settings(self) -> AppSettings:
        """Build the full AppSettings object from DB + env defaults."""
        db_values = self._load_db_settings()
        return self._build(db_values)

    def update_settings(self, flat_updates: dict[str, Any]) -> AppSettings:
        """Upsert *flat_updates* into the system_settings table and return
        the refreshed AppSettings."""
        for key, value in flat_updates.items():
            if key not in _SETTINGS_MAP:
                logger.warning("Ignoring unknown setting key: %s", key)
                continue
            str_value = str(value).lower() if isinstance(value, bool) else str(value)
            existing = (
                self.db.query(SystemSetting)
                .filter(SystemSetting.key == key)
                .first()
            )
            if existing:
                existing.value = str_value
            else:
                self.db.add(SystemSetting(key=key, value=str_value))
        self.db.commit()
        return self.get_settings()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_db_settings(self) -> dict[str, str]:
        rows = self.db.query(SystemSetting).all()
        return {r.key: r.value for r in rows if r.value is not None}

    def _resolve(
        self, key: str, db_values: dict[str, str], schema_default: Any
    ) -> Any:
        """Resolve a single setting: DB > env var > schema default."""
        # 1. DB value
        if key in db_values:
            _, target_type = _SETTINGS_MAP[key]
            try:
                return _cast(db_values[key], target_type)
            except (ValueError, TypeError):
                logger.warning(
                    "Invalid DB value for %s: %r, falling back", key, db_values[key]
                )

        # 2. Env-var value
        env_attr, _ = _SETTINGS_MAP.get(key, ("", str))
        if env_attr and hasattr(env_settings, env_attr):
            return getattr(env_settings, env_attr)

        # 3. Schema default
        return schema_default

    def _build(self, db_values: dict[str, str]) -> AppSettings:
        r = lambda key, default: self._resolve(key, db_values, default)  # noqa: E731

        return AppSettings(
            analysis_models=AnalysisModelSettings(
                diarization={
                    "enabled": r("diarization.enabled", True),
                    "min_speakers": r("diarization.min_speakers", 1),
                    "max_speakers": r("diarization.max_speakers", 20),
                },
                event_detection={
                    "enabled": r("event_detection.enabled", True),
                    "model": r("event_detection.model", "yamnet"),
                    "confidence_threshold": r(
                        "event_detection.confidence_threshold", 0.5
                    ),
                },
                separation={
                    "enabled": r("separation.enabled", True),
                    "model": r("separation.model", "sam_audio"),
                    "sam_model_size": r("separation.sam_model_size", "base"),
                    "chunk_duration": r("separation.chunk_duration", 25),
                },
                enhancement={
                    "enabled": r("enhancement.enabled", False),
                    "noise_reduction": r("enhancement.noise_reduction", 0.5),
                },
                emotion_detection={
                    "enabled": r("emotion_detection.enabled", False),
                    "use_diarization": r("emotion_detection.use_diarization", True),
                },
                vad={
                    "enabled": r("vad.enabled", False),
                    "threshold": r("vad.threshold", 0.5),
                },
            ),
            audio_processing=AudioProcessingSettings(
                sample_rate=r("audio.sample_rate", 16000),
                channels=r("audio.channels", 1),
                chunk_duration=r("audio.chunk_duration", 30),
            ),
            export=ExportSettings(
                format=r("export.format", "wav"),
                sample_rate=r("export.sample_rate", 44100),
                bit_depth=r("export.bit_depth", 16),
            ),
            gpu=GpuSettings(
                use_fp16=r("gpu.use_fp16", True),
                use_bf16=r("gpu.use_bf16", False),
                gpu_memory_fraction=r("gpu.memory_fraction", 0.9),
            ),
            analysis_toggles=AnalysisToggles(
                enable_bpm=r("analysis.enable_bpm", True),
                enable_key=r("analysis.enable_key", True),
                enable_loudness=r("analysis.enable_loudness", True),
            ),
        )
