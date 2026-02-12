"""
Settings Schemas

Pydantic schemas for the settings API.
"""

from pydantic import BaseModel, Field


class DiarizationSettings(BaseModel):
    enabled: bool = True
    min_speakers: int = Field(1, ge=1, le=50)
    max_speakers: int = Field(20, ge=1, le=50)


class EventDetectionSettings(BaseModel):
    enabled: bool = True
    model: str = "yamnet"  # "yamnet" | "beats" | "ast"
    confidence_threshold: float = Field(0.5, ge=0.0, le=1.0)


class SeparationSettings(BaseModel):
    enabled: bool = True
    model: str = "sam_audio"
    sam_model_size: str = "base"
    chunk_duration: int = Field(25, ge=5, le=120)


class EnhancementSettings(BaseModel):
    enabled: bool = False
    noise_reduction: float = Field(0.5, ge=0.0, le=1.0)


class EmotionDetectionSettings(BaseModel):
    enabled: bool = False
    use_diarization: bool = True


class VadSettings(BaseModel):
    enabled: bool = False
    threshold: float = Field(0.5, ge=0.0, le=1.0)


class AnalysisModelSettings(BaseModel):
    diarization: DiarizationSettings = Field(default_factory=DiarizationSettings)
    event_detection: EventDetectionSettings = Field(
        default_factory=EventDetectionSettings
    )
    separation: SeparationSettings = Field(default_factory=SeparationSettings)
    enhancement: EnhancementSettings = Field(default_factory=EnhancementSettings)
    emotion_detection: EmotionDetectionSettings = Field(
        default_factory=EmotionDetectionSettings
    )
    vad: VadSettings = Field(default_factory=VadSettings)


class AudioProcessingSettings(BaseModel):
    sample_rate: int = 16000
    channels: int = 1
    chunk_duration: int = 30


class ExportSettings(BaseModel):
    format: str = "wav"
    sample_rate: int = 44100
    bit_depth: int = 16


class GpuSettings(BaseModel):
    use_fp16: bool = True
    use_bf16: bool = False
    gpu_memory_fraction: float = Field(0.9, ge=0.3, le=1.0)


class AnalysisToggles(BaseModel):
    enable_bpm: bool = True
    enable_key: bool = True
    enable_loudness: bool = True


class AppSettings(BaseModel):
    """Complete application settings returned by GET /settings."""

    analysis_models: AnalysisModelSettings = Field(
        default_factory=AnalysisModelSettings
    )
    audio_processing: AudioProcessingSettings = Field(
        default_factory=AudioProcessingSettings
    )
    export: ExportSettings = Field(default_factory=ExportSettings)
    gpu: GpuSettings = Field(default_factory=GpuSettings)
    analysis_toggles: AnalysisToggles = Field(default_factory=AnalysisToggles)


class SettingsUpdate(BaseModel):
    """Partial update accepted by PUT /settings. All fields optional."""

    analysis_models: AnalysisModelSettings | None = None
    audio_processing: AudioProcessingSettings | None = None
    export: ExportSettings | None = None
    gpu: GpuSettings | None = None
    analysis_toggles: AnalysisToggles | None = None
