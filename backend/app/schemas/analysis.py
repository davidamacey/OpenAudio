"""
Analysis Schemas

Pydantic schemas for analysis API requests and responses.
"""

from uuid import UUID

from pydantic import BaseModel, Field


class DiarizationRequest(BaseModel):
    """Schema for diarization request."""

    min_speakers: int | None = Field(None, ge=1, le=50)
    max_speakers: int | None = Field(None, ge=1, le=50)
    num_speakers: int | None = Field(None, ge=1, le=50)
    extract_embeddings: bool = True


class DiarizationResponse(BaseModel):
    """Schema for diarization response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str


class EventDetectionRequest(BaseModel):
    """Schema for event detection request."""

    model: str = Field("yamnet", description="Detection model: yamnet, beats, or ast")
    confidence_threshold: float = Field(0.3, ge=0.0, le=1.0)
    min_duration: float = Field(0.1, ge=0.0)


class EventDetectionResponse(BaseModel):
    """Schema for event detection response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str


class SeparationRequest(BaseModel):
    """Schema for source separation request."""

    text_prompt: str | None = Field(None, description="Text prompt for SAM Audio separation")
    start_time: float | None = Field(
        None, ge=0, description="Start time in seconds for region-scoped separation"
    )
    end_time: float | None = Field(
        None, gt=0, description="End time in seconds for region-scoped separation"
    )
    model_size: str = Field("base", description="SAM Audio model size: small, base, large")
    chunk_duration: int = Field(25, ge=5, le=120, description="Chunk duration in seconds")


class SeparationResponse(BaseModel):
    """Schema for separation response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str


class EnhancementRequest(BaseModel):
    """Schema for enhancement request."""

    noise_reduction: float = Field(1.0, ge=0.0, le=2.0)
    atten_limit: float = Field(100.0, ge=0.0)


class EnhancementResponse(BaseModel):
    """Schema for enhancement response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str


class FeatureExtractionRequest(BaseModel):
    """Schema for feature extraction request."""

    features: list[str] | None = Field(None, description="Features to extract")
    frame_size: int = Field(2048, ge=256, le=8192)
    hop_size: int = Field(1024, ge=128, le=4096)


class FeatureExtractionResponse(BaseModel):
    """Schema for feature extraction response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str


class SpeakerClusteringRequest(BaseModel):
    """Schema for speaker clustering request."""

    collection_id: UUID | None = None
    file_ids: list[UUID] | None = None
    threshold: float = Field(0.7, ge=0.0, le=1.0)
    method: str = Field("agglomerative", description="Clustering method")


class SpeakerClusteringResponse(BaseModel):
    """Schema for speaker clustering response."""

    task_id: UUID
    status: str
    message: str


class EmotionDetectionRequest(BaseModel):
    """Schema for emotion detection request."""

    use_diarization: bool = True


class EmotionDetectionResponse(BaseModel):
    """Schema for emotion detection response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str


class VadRequest(BaseModel):
    """Schema for VAD request."""

    threshold: float = Field(0.5, ge=0.0, le=1.0)
    min_speech_duration_ms: int = Field(250, ge=50, le=2000)
    min_silence_duration_ms: int = Field(100, ge=50, le=2000)


class VadResponse(BaseModel):
    """Schema for VAD response."""

    task_id: UUID
    file_id: UUID
    status: str
    message: str
